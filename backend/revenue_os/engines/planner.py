"""Turns strategy into work: a weekly content plan and a ranked list of next actions."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..business import content, finance
from ..business.commerce import shop_products
from ..business.crm import WIN_RATE
from ..config import config
from ..core.db import utcnow
from ..core.events import emit
from ..core.queue import job
from ..models import (
    Account,
    Approval,
    ContentItem,
    ContentMetric,
    Decision,
    DigitalOrder,
    Lead,
    Project,
    Publication,
    ShopOrder,
    Signal,
)
from .decisions import param


def pick(options: list[str], weights: dict, used: dict[str, int]) -> str:
    """The option furthest below its share. Deterministic, and every option keeps getting some exposure."""
    return min(options, key=lambda o: ((used.get(o, 0) + 1) / max(0.05, weights.get(o, 1.0)), options.index(o)))


def plan_week(s: Session) -> dict:
    tz, now = ZoneInfo(config.timezone), utcnow()
    made, skipped = [], []
    planned = [c for c in s.scalars(select(ContentItem).where(ContentItem.status != "archived")) if (c.meta or {}).get("plan")]
    for a in s.scalars(select(Account).where(Account.status == "active", Account.can_publish.is_(True))):
        st = a.strategy or {}
        topics, formats = st.get("topics") or [], [f for f in st.get("formats", []) if f in content.writer.FORMATS]
        if not topics or not formats:
            skipped.append({"account": a.name, "reason": "no_topics"})
            continue
        mine = [c for c in planned if c.meta["plan"]["account_id"] == a.id]
        ahead = [c for c in mine if datetime.fromisoformat(c.meta["plan"]["slot"]) > now]
        want = max(1, round(st.get("weekly_target", 3) * a.allocation))
        used_t: dict[str, int] = {}
        used_f: dict[str, int] = {}
        for c in mine:
            used_t[c.topic] = used_t.get(c.topic, 0) + 1
            used_f[c.format] = used_f.get(c.format, 0) + 1
        taken = {c.meta["plan"]["slot"] for c in mine}
        hours = st.get("posting_hours") or [19]
        for i in range(want - len(ahead)):
            topic, fmt = pick(topics, st.get("topic_weights", {}), used_t), pick(formats, st.get("format_weights", {}), used_f)
            used_t[topic], used_f[fmt] = used_t.get(topic, 0) + 1, used_f.get(fmt, 0) + 1
            day = now.astimezone(tz).date() + timedelta(days=1 + (i * 7) // want)
            slot = None
            for extra in range(21):
                cand = datetime.combine(day + timedelta(days=extra), time(hours[(i + extra) % len(hours)]), tz).isoformat()
                if cand not in taken:
                    slot = cand
                    break
            if not slot:
                break
            taken.add(slot)
            c = content.create(s, {"topic": topic, "format": fmt, "language": a.language,
                                   "engine": "youtube" if a.platform == "youtube" else "social",
                                   "aspect": "1:1" if a.platform == "linkedin" else "9:16", "brief": {"audience": st.get("audience", "")}})
            c.status, c.meta = "idea", {**c.meta, "plan": {"account_id": a.id, "slot": slot}}
            made.append(c.id)
    emit(s, "content")
    return {"created": made, "skipped": skipped}


@job("planner.week", "Plan next week's content", "วางแผนคอนเทนต์สัปดาห์หน้า")
def plan_job(ctx):
    with ctx.session() as s:
        return plan_week(s)


def next_actions(s: Session, limit: int = 12) -> list[dict]:
    """What to do next. Money values come only from recorded deals, orders and stock, and are labelled."""
    t, out = finance.today(), []

    def add(code, en, th, link, *, value=0, minutes=10, urgency=1.0, engine="general"):
        w = param(s, f"engine_weight:{engine}") if engine != "general" else 1.0
        out.append({"code": code, "en": en, "th": th, "link": link, "value": value, "minutes": minutes, "engine": engine,
                    "score": round(w * urgency * (100 + min(900, value / 100 / max(1, minutes))), 1)})

    n = s.scalar(select(func.count(Approval.id)).where(Approval.status == "pending"))
    if n:
        add("approvals", f"Review {n} waiting approval{'s' if n > 1 else ''}", f"ตรวจคำขออนุมัติที่รออยู่ {n} รายการ", "/automation", minutes=2 * n, urgency=2.2)
    for a in s.scalars(select(Account).join(Publication, Account.id == Publication.account_id).where(
            Publication.status == "needs_check").limit(5)):
        add("needs_check", f"Check whether the post on {a.name} went live", f"ตรวจว่าโพสต์บน {a.name} ขึ้นแล้วหรือยัง", "/content", minutes=3, urgency=3)
    n = s.scalar(select(func.count(Publication.id)).where(Publication.status == "assisted_ready"))
    if n:
        add("assisted", f"Post {n} prepared item{'s' if n > 1 else ''} by hand", f"โพสต์งานที่เตรียมไว้แล้วด้วยตัวเอง {n} ชิ้น", "/content", minutes=4 * n, urgency=1.8, engine="social")
    for lead in s.scalars(select(Lead).where(Lead.stage.in_(("new", "qualified", "contacted", "proposal")), Lead.do_not_contact.is_(False))):
        exp = round(lead.value * WIN_RATE[lead.stage])
        if lead.next_action_at and lead.next_action_at <= t:
            late = (t - lead.next_action_at).days
            add("follow_up", f"Follow up with {lead.business}" + (f" ({late} day{'s' if late > 1 else ''} late)" if late else ""),
                f"ติดตาม {lead.business}" + (f" (เลยกำหนด {late} วัน)" if late else ""), "/crm", value=exp, minutes=15, urgency=min(2.5, 1.5 + late / 10), engine="agency")
        elif lead.stage == "new" and lead.score >= 45:
            add("first_contact", f"Contact {lead.business} (score {lead.score})", f"ติดต่อ {lead.business} (คะแนน {lead.score})", "/crm", value=exp, minutes=20, urgency=1.1, engine="agency")
    for pr in s.scalars(select(Project).where(Project.status == "active", Project.due <= t + timedelta(days=3))):
        add("project_due", f"Deliver '{pr.name}' by {pr.due}", f"ส่งมอบ '{pr.name}' ภายใน {pr.due}", "/crm", value=pr.value, minutes=120, urgency=2, engine="agency")
    n, v = s.execute(select(func.count(DigitalOrder.id), func.coalesce(func.sum(DigitalOrder.amount), 0)).where(DigitalOrder.status == "prepared")).one()
    if n:
        add("deliver", f"Send {n} paid digital order{'s' if n > 1 else ''}", f"ส่งสินค้าดิจิทัลที่ชำระแล้ว {n} รายการ", "/products", value=v, minutes=3 * n, urgency=2.5, engine="digital")
    n, v = s.execute(select(func.count(ShopOrder.id), func.coalesce(func.sum(ShopOrder.amount), 0)).where(ShopOrder.status == "to_ship")).one()
    if n:
        add("ship", f"Ship {n} shop order{'s' if n > 1 else ''}", f"จัดส่งคำสั่งซื้อ {n} รายการ", "/research?tab=shop", value=v, minutes=5 * n, urgency=2.4, engine="ecommerce")
    for p in shop_products(s):
        if p["reorder_qty"] and p["status"] == "active" and (p["days_left"] is None or p["days_left"] <= p["lead_days"]):
            add("restock", f"Reorder {p['reorder_qty']} × {p['name']}", f"สั่ง {p['name']} เพิ่ม {p['reorder_qty']} ชิ้น", "/research?tab=shop",
                value=max(0, p["unit_profit"] * p["reorder_qty"]), minutes=15, urgency=1.6, engine="ecommerce")
    n = s.scalar(select(func.count(ContentItem.id)).where(ContentItem.status.in_(("idea", "scripted"))))
    if n:
        add("write", f"Fill in the facts for {n} planned video{'s' if n > 1 else ''}", f"ใส่ข้อเท็จจริงให้วิดีโอที่วางแผนไว้ {n} ชิ้น", "/content", minutes=15 * min(n, 4), urgency=1.2, engine="social")
    old = utcnow() - timedelta(days=4)
    n = s.scalar(select(func.count(Publication.id)).where(Publication.status == "published", Publication.published_at < old,
                                                          Publication.id.not_in(select(ContentMetric.publication_id))))
    if n:
        add("metrics", f"Add statistics for {n} published post{'s' if n > 1 else ''}", f"กรอกสถิติของโพสต์ที่เผยแพร่แล้ว {n} ชิ้น", "/growth", minutes=2 * n, urgency=1.3)
    n = s.scalar(select(func.count(Signal.id)).where(Signal.status == "new", Signal.relevance >= 40, Signal.flagged.is_(False)))
    if n:
        add("signals", f"Look at {n} relevant new signal{'s' if n > 1 else ''}", f"ดูสัญญาณใหม่ที่เกี่ยวข้อง {n} รายการ", "/radar", minutes=5, urgency=0.8, engine="radar")
    if not s.scalar(select(func.count(Account.id))):
        add("accounts", "Import your existing accounts", "นำเข้าบัญชีที่มีอยู่", "/accounts", minutes=10, urgency=3)
    n = s.scalar(select(func.count(Decision.id)).where(Decision.status == "rolled_back", Decision.closed_at > utcnow() - timedelta(days=7)))
    if n:
        add("rollbacks", f"Read why {n} change{'s were' if n > 1 else ' was'} undone", f"ดูเหตุผลที่ระบบย้อนการเปลี่ยนแปลง {n} รายการ", "/decisions", minutes=5, urgency=0.9)
    return sorted(out, key=lambda x: -x["score"])[:limit]
