"""Synthetic sample dataset. Every row is flagged is_demo and lives apart from real data."""

from __future__ import annotations

import math
import random
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from ..config import config
from ..core.db import Base, DemoScoped, utcnow
from ..engines import decisions, experiments
from ..models import (
    Account,
    AffiliateProduct,
    ContentItem,
    DigitalOrder,
    DigitalProduct,
    FeedSource,
    Publication,
    Service,
    ShopProduct,
    Signal,
    TimeEntry,
)
from . import accounts, commerce, content, crm, finance, publishing, radar


def clear(s: Session) -> None:
    assert s.info["demo"] is True
    s.execute(update(ContentItem).values(video_asset_id=None, thumb_asset_id=None, source_content_id=None))
    for table in reversed(Base.metadata.sorted_tables):
        cls = next((m.class_ for m in Base.registry.mappers if m.local_table is table), None)
        if cls and issubclass(cls, DemoScoped):
            s.execute(delete(cls))


def seed(s: Session) -> dict:
    clear(s)
    rnd, tz, today = random.Random(20), ZoneInfo(config.timezone), finance.today()
    decisions.ensure_parameters(s)
    accs = []
    for platform, pid, name, niche, topics, best, scale in (
            ("youtube", "UC" + "demo0000000000000000A1", "Demo ช่องครัวง่าย", "อาหาร", ["เมนูประหยัด", "เทคนิคครัว"], 20, 2400),
            ("youtube", "UC" + "demo0000000000000000A2", "Demo Tech สั้นๆ", "เทคโนโลยี", ["รีวิวแอป", "ทิปมือถือ"], 12, 1500),
            ("facebook", "100000000000001", "Demo เพจบ้านสวน", "ไลฟ์สไตล์", ["จัดสวน", "ของใช้ในบ้าน"], 20, 900),
            ("tiktok", "demo.gadget", "Demo Gadget", "แกดเจ็ต", ["แกดเจ็ตราคาถูก", "แกะกล่อง"], 21, 3100),
            ("shopee", "900001", "Demo ร้านของใช้", "ของใช้ในบ้าน", [], 19, 0)):
        a, _ = accounts.register(s, {"platform": platform, "platform_account_id": pid, "name": name, "niche": niche,
                                     "owner_email": "owner@example.com", "language": "th"}, "demo")
        a.can_publish = platform != "shopee"
        a.strategy = {**accounts.DEFAULT_STRATEGY, "topics": topics, "formats": ["problem-solution", "list"], "posting_hours": [18]}
        accs.append((a, best, scale))
        followers = rnd.randint(800, 9000)
        for d in range(90, -1, -1):
            if scale:
                followers += rnd.randint(-2, 26)
                accounts.save_metric(s, a.id, today - timedelta(days=d), {"followers": followers, "views": int(scale * rnd.uniform(0.5, 1.6)),
                                                                          "engagements": int(scale * rnd.uniform(0.02, 0.09)), "ctr_pct": round(rnd.uniform(3, 9), 1),
                                                                          "avg_view_pct": round(rnd.uniform(28, 62), 1)}, "demo")
    n = 0
    for a, best, scale in accs[:4]:
        for i in range(26):
            when = datetime.combine(today - timedelta(days=84 - i * 3), time(best if i % 2 else 18), tz)
            topic, fmt = a.strategy["topics"][i % 4 // 2], ("problem-solution", "list")[i % 3 % 2]
            c = ContentItem(topic=topic, title=f"ตัวอย่าง {topic} #{i + 1}", format=fmt, engine="youtube" if a.platform == "youtube" else "social",
                            status="ready", brief={}, script=[{"kind": "hook", "text": f"ตัวอย่าง {topic}", "seconds": 5}], meta={}, quality={"passed": True, "checks": []})
            s.add(c)
            s.flush()
            p = Publication(content_id=c.id, account_id=a.id, expected_account_ref=accounts.ref(a), title=c.title, scheduled_at=when, published_at=when,
                            status="published", mode="assisted", url=f"https://example.com/demo/{c.id}")
            s.add(p)
            s.flush()
            views = int(math.exp(rnd.gauss(math.log(scale), 0.35)) * (1.7 if i % 2 else 1) * (1.3 if topic == a.strategy["topics"][0] else 1))
            for age, share in ((3, 0.6), (7, 1.0), (14, 1.2)):
                if when.date() + timedelta(days=age) > today:
                    continue
                publishing.save_content_metric(s, p.id, when.date() + timedelta(days=age), {"views": int(views * share), "likes": int(views * share * 0.05),
                                                                                            "comments": int(views * share * 0.006), "shares": int(views * share * 0.01)}, "demo")
            n += 1
    facts = ["ใช้ไฟ 5 วัตต์", "รับประกัน 1 ปี", "มีสายยาว 1.5 เมตร"]
    for i, (name, price, pct, clicks, rate) in enumerate((("Demo โคมไฟตั้งโต๊ะ", 39000, 9, 900, 0.035), ("Demo ขวดน้ำเก็บความเย็น", 25000, 7, 620, 0.022),
                                                          ("Demo ที่วางมือถือ", 9900, 12, 780, 0.028), ("Demo หูฟังไร้สาย", 89000, 5, 540, 0.002))):
        p = AffiliateProduct(name=name, url=f"https://example.com/demo-product-{i}", price=price, commission_pct=pct, rating=4.2 + i * 0.2, sold=400 * (i + 1),
                             facts=facts, category="ของใช้")
        s.add(p)
        s.flush()
        link = commerce.make_link(s, p, accs[i % 4][0].id, None, "")
        for d in range(30, 0, -1):
            c = max(0, int(rnd.gauss(clicks / 30, 5)))
            o = sum(rnd.random() < rate for _ in range(c))
            commerce.save_affiliate_stat(s, link, today - timedelta(days=d), c, o, round(o * price * pct / 100))
    for sku, name, price, cost, stock, per_day in (("DEMO-01", "Demo กล่องจัดระเบียบ", 15900, 7000, 9, 0.9), ("DEMO-02", "Demo ผ้าไมโครไฟเบอร์", 8900, 3100, 140, 1.6),
                                                   ("DEMO-03", "Demo ตะขอติดผนัง", 5900, 1500, 0, 0.7)):
        p = ShopProduct(sku=sku, name=name, price=price, cost=cost, fee_pct=9, stock=400, reorder_point=10, account_id=accs[4][0].id)
        s.add(p)
        s.flush()
        for d in range(60, -1, -1):
            if rnd.random() < per_day / 1.5:
                commerce.shop_order(s, {"sku": sku, "order_ref": f"D{sku[-2:]}{d:03d}", "day": today - timedelta(days=d), "qty": rnd.choice([1, 1, 2]),
                                        "status": "completed" if d > 4 else rnd.choice(["to_ship", "shipped"])})
        p.stock = stock
    dp = DigitalProduct(name="Demo เทมเพลตบัญชีร้านค้า", price=29000, status="live", license_keys=True, description="ไฟล์ตัวอย่าง")
    s.add(dp)
    s.flush()
    for d in range(55, 0, -5):
        s.add(DigitalOrder(product_id=dp.id, order_ref=f"DEMO-{d}", buyer_name=f"Demo ลูกค้า {d}", amount=dp.price, status="delivered", license_key=f"DEMO-{d:04d}",
                           created_at=utcnow() - timedelta(days=d)))
        finance.post(s, kind="revenue", amount=dp.price, engine="digital", category="product", day=today - timedelta(days=d), source="digital", external_ref=f"DEMO-{d}",
                     description=dp.name)
    for d in (62, 32, 2):
        finance.post(s, kind="expense", amount=45000, engine="general", category="internet", day=today - timedelta(days=d), description="Demo ค่าอินเทอร์เน็ต")
        finance.post(s, kind="expense", amount=60000, engine="social", category="equipment", day=today - timedelta(days=d), description="Demo อุปกรณ์ถ่ายทำ")
    for d in range(56, 0, -7):
        for a, _, _ in accs[:4]:
            s.add(TimeEntry(day=today - timedelta(days=d), minutes=rnd.randint(60, 200), engine="youtube" if a.platform == "youtube" else "social", account_id=a.id))
        finance.post(s, kind="revenue", amount=rnd.randint(30, 90) * 1000, engine="youtube", category="ads", day=today - timedelta(days=d), account_id=accs[0][0].id, description="Demo รายได้โฆษณา")
    svc = []
    for name, price, days, items in (("Demo เว็บไซต์หน้าเดียว", 890000, 10, ["ออกแบบหน้าเว็บ", "ทำให้รองรับมือถือ", "ส่งมอบไฟล์"]),
                                     ("Demo ระบบตอบแชตอัตโนมัติ", 1290000, 14, ["รวบรวมคำถาม", "ตั้งค่าระบบ", "ทดสอบกับทีม"])):
        x = Service(name=name, price=price, delivery_days=days, deliverables=items, description="ตัวอย่างบริการ")
        s.add(x)
        svc.append(x)
    s.flush()
    for i, (biz, stage, need, budget) in enumerate((("Demo ร้านกาแฟริมคลอง", "new", "เว็บไซต์ร้าน", 900000), ("Demo คลินิกยิ้มใส", "contacted", "ระบบจองคิว", 1500000),
                                                    ("Demo ร้านเสริมสวยฟ้า", "new", "", None), ("Demo โรงแรมเล็กเชียงใหม่", "qualified", "เว็บจองห้อง", 2500000))):
        lead, _ = crm.add_lead(s, {"business": biz, "phone": f"000-000-00{i:02d}", "need": need, "budget": budget, "category": "demo", "source": "inbound" if i == 1 else "manual"})
        lead.stage, lead.next_action, lead.next_action_at = stage, "โทรติดตาม", today + timedelta(days=i - 1)
    lead, _ = crm.add_lead(s, {"business": "Demo ร้านอาหารบ้านทุ่ง", "phone": "000-000-0099", "need": "เว็บไซต์พร้อมเมนู", "budget": 900000})
    pr = crm.make_proposal(s, lead, [svc[0].id], "th")
    crm.proposal_status(s, pr, "sent")
    proj = crm.proposal_status(s, pr, "accepted")
    crm.record_payment(s, proj, 445000, "deposit")
    f = FeedSource(name="Demo feed", url="https://example.com/demo-feed", enabled=False)
    s.add(f)
    s.flush()
    for i, t in enumerate(("ร้านอาหารเล็กมองหาระบบอัตโนมัติ", "เทรนด์ของใช้ในบ้านราคาประหยัด")):
        s.add(Signal(source_id=f.id, guid=f"demo-{i}", title=t, relevance=80 - 40 * i, matched=["ระบบอัตโนมัติ"][: 1 - i], traffic=2000))
    for o in ({"title": "Demo แพ็กเกจดูแลเพจร้านอาหาร", "engine": "agency", "demand": 70, "competition": 55, "fit": 80, "est_monthly_revenue": 1500000, "est_cost": 50000,
               "est_hours": 20, "confidence": 45, "evidence": "ตัวอย่าง"},
              {"title": "Demo ขายเทมเพลตแผนคอนเทนต์", "engine": "digital", "demand": 50, "competition": 70, "fit": 75, "est_monthly_revenue": 400000, "est_hours": 12, "confidence": 30}):
        radar.save(s, o)
    e = experiments.create(s, {"name": "Demo ปกแบบมีตัวเลข", "hypothesis": "ปกที่มีตัวเลขได้คลิกมากกว่า", "engine": "youtube", "metric": "CTR", "variants": ["ปกเดิม", "มีตัวเลข"], "min_sample": 1200})
    experiments.record(s, e, 0, 900, 41)
    experiments.record(s, e, 1, 880, 58)
    content.create(s, {"topic": "เมนูประหยัด", "format": "list", "brief": {"points": ["ไข่ 2 ฟองทำได้ 3 เมนู", "ผักตลาดเช้าราคาถูกกว่า", "แบ่งหมูเป็นมื้อก่อนแช่แข็ง"], "audience": "คนอยู่หอ"}})
    s.flush()
    for a, _, _ in accs:
        (a.health, a.health_detail), a.health_checked_at = accounts.assess(s, a), utcnow()
    r = decisions.run(s)
    return {"posts": n, "accounts": len(accs), "decisions": len(r["decisions"]), "check": s.scalar(select(Account.id).limit(1)) is not None}
