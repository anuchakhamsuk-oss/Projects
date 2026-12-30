"""Leads, qualification, proposals and delivery. Outreach is drafted here and always sent by a person."""

from __future__ import annotations

from datetime import timedelta

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core import audit, settings
from ..core.db import utcnow
from ..core.events import emit
from ..core.queue import PermanentError, job
from ..core.safety import clean_text, fetch_public, looks_like_injection
from ..models import Lead, LeadActivity, Project, Proposal, Service
from .finance import post, today

STAGES = ["new", "qualified", "contacted", "proposal", "won", "lost"]
WIN_RATE = {"new": 0.05, "qualified": 0.15, "contacted": 0.25, "proposal": 0.5, "won": 1.0, "lost": 0.0}
FIELDS = ("business", "contact_name", "phone", "email", "website", "social", "category", "area", "need", "notes", "next_action")


def score(lead: Lead) -> tuple[int, list[dict]]:
    """Transparent points. Each reason is shown next to the score."""
    r = []

    def add(points: int, en: str, th: str) -> None:
        r.append({"points": points, "en": en, "th": th})

    if lead.phone or lead.email:
        add(20, "Direct contact details", "มีช่องทางติดต่อโดยตรง")
    elif lead.social:
        add(8, "Reachable through social media", "ติดต่อผ่านโซเชียลได้")
    if lead.need:
        add(25, "States a specific need", "ระบุความต้องการชัดเจน")
    if lead.budget:
        add(20 if lead.budget >= 1_000_000 else 10, "Has a budget", "มีงบประมาณ")
    if not lead.website:
        add(15, "No website found: a clear first project", "ยังไม่มีเว็บไซต์ เริ่มงานแรกได้ชัดเจน")
    if lead.contact_name:
        add(5, "Named contact", "ทราบชื่อผู้ติดต่อ")
    if lead.source in ("referral", "inbound"):
        add(15, "Came to you", "ลูกค้าติดต่อเข้ามาเอง")
    if lead.do_not_contact:
        r.clear()
        add(0, "Marked do not contact", "ห้ามติดต่อ")
    return min(100, sum(x["points"] for x in r)), r


def rescore(lead: Lead) -> None:
    lead.score, lead.score_reasons = score(lead)


def add_lead(s: Session, data: dict, source: str = "manual", source_ref: str | None = None) -> tuple[Lead, bool]:
    business = clean_text(data.get("business"), 160)
    if not business:
        raise ValueError("business name is required")
    source = data.get("source") or source
    if source_ref:
        old = s.scalar(select(Lead).where(Lead.source == source, Lead.source_ref == source_ref))
        if old:
            return old, False
    phone, email = clean_text(data.get("phone"), 40), clean_text(data.get("email"), 120).lower()
    for col, val in ((Lead.phone, phone), (Lead.email, email)):
        if val and (old := s.scalar(select(Lead).where(col == val))):
            return old, False
    lead = Lead(source=source, source_ref=source_ref, budget=data.get("budget"), value=data.get("value") or data.get("budget") or 0,
                **{f: clean_text(data.get(f), 1000 if f in ("notes", "need") else 160) for f in FIELDS})
    lead.phone, lead.email = phone, email
    rescore(lead)
    s.add(lead)
    s.flush()
    emit(s, "crm", id=lead.id)
    return lead, True


def move(s: Session, lead: Lead, stage: str, note: str = "") -> None:
    if stage not in STAGES:
        raise ValueError("unknown stage")
    if lead.do_not_contact and stage in ("contacted", "proposal"):
        raise ValueError("this lead asked not to be contacted")
    before, lead.stage, lead.stage_changed_at = lead.stage, stage, utcnow()
    s.add(LeadActivity(lead_id=lead.id, kind="stage", body=f"{before} → {stage}{': ' + clean_text(note, 300) if note else ''}"))
    audit.record(s, "owner", "lead.stage", f"lead:{lead.id}", before=before, after=stage)
    emit(s, "crm", id=lead.id)


def outreach_draft(s: Session, lead: Lead, language: str = "th") -> str:
    if lead.do_not_contact:
        raise ValueError("this lead asked not to be contacted")
    brand = settings.get(s, "brand_name") or ("【ชื่อคุณหรือชื่อร้าน】" if language == "th" else "【your name】")
    if language == "th":
        why = f"เห็นว่าทางร้านกำลังมองหา{lead.need}" if lead.need else \
            "ลองค้นหาแล้วยังไม่พบเว็บไซต์ของร้าน" if not lead.website else "ได้ดูเว็บไซต์ของร้านแล้ว 【ใส่สิ่งที่สังเกตเห็นจริง】"
        return (f"สวัสดีครับ{' คุณ' + lead.contact_name if lead.contact_name else ''} ผม{brand}ครับ\n\n"
                f"{why} เลยอยากเสนอแนวทางสั้น ๆ ที่น่าจะช่วย {lead.business} ได้\n"
                "ถ้าสนใจ ผมส่งตัวอย่างให้ดูก่อนได้ครับ ถ้าไม่สะดวก แจ้งได้เลย ผมจะไม่ติดต่อซ้ำครับ")
    why = f"I saw you are looking for {lead.need}." if lead.need else \
        "I looked for your website and could not find one." if not lead.website else "I looked at your website. 【add what you noticed】"
    return (f"Hello{' ' + lead.contact_name if lead.contact_name else ''}, this is {brand}.\n\n{why} I have a short idea that may "
            f"help {lead.business}.\nI can send an example first. If this is not a good time, tell me and I will not contact you again.")


def make_proposal(s: Session, lead: Lead, service_ids: list[int], language: str, discount_pct: float = 0, note: str = "") -> Proposal:
    if not 0 <= discount_pct <= 50:
        raise ValueError("discount must be 0 to 50 percent")
    services = [x for x in (s.get(Service, i) for i in service_ids) if x and x.active]
    if not services:
        raise ValueError("choose at least one service")
    lines = [{"service_id": x.id, "name": x.name, "description": x.description, "price": x.price, "days": x.delivery_days,
              "deliverables": x.deliverables} for x in services]
    total = round(sum(x["price"] for x in lines) * (1 - discount_pct / 100))
    valid, days = today() + timedelta(days=15), max(x["days"] for x in lines)
    brand, details = settings.get(s, "brand_name"), settings.get(s, "seller_details")
    th = language == "th"
    baht = f"{total / 100:,.2f}"
    body = [f"# {'ใบเสนอราคา' if th else 'Proposal'}: {lead.business}", "", f"{'ผู้เสนอ' if th else 'From'}: {brand or '-'}", details, "",
            f"## {'ความต้องการ' if th else 'What you need'}",
            lead.need or ("【สรุปความต้องการของลูกค้า】" if th else "【summarise the customer's need】"), ""]
    if note:
        body += [clean_text(note, 1000), ""]
    body.append(f"## {'ขอบเขตงาน' if th else 'Scope'}")
    for x in lines:
        body += [f"### {x['name']}: {x['price'] / 100:,.2f} {'บาท' if th else 'THB'}", x["description"],
                 *[f"- {d}" for d in x["deliverables"]], ""]
    if discount_pct:
        body.append(f"{'ส่วนลด' if th else 'Discount'}: {discount_pct:g}%")
    body += [f"## {'ราคารวม' if th else 'Total'}: {baht} {'บาท' if th else 'THB'}", "",
             (f"ระยะเวลาส่งมอบประมาณ {days} วันหลังได้รับข้อมูลครบ ใบเสนอราคานี้ใช้ได้ถึง {valid:%d/%m/%Y}" if th else
              f"Delivery takes about {days} days once we have everything we need. Valid until {valid:%d %b %Y}.")]
    p = Proposal(lead_id=lead.id, title=f"{lead.business} · {services[0].name}", language=language, lines=lines, total=total,
                 body="\n".join(body), valid_until=valid)
    s.add(p)
    lead.value = total
    s.flush()
    audit.record(s, "owner", "proposal.created", f"proposal:{p.id}", lead=lead.id, total=total)
    emit(s, "crm", id=lead.id)
    return p


def proposal_status(s: Session, p: Proposal, status: str) -> Project | None:
    allowed = {"draft": {"sent"}, "sent": {"accepted", "declined"}, "declined": {"sent"}, "accepted": set()}
    if status not in allowed[p.status]:
        raise ValueError(f"a {p.status} proposal cannot become {status}")
    if status == "sent" and "【" in p.body:
        raise ValueError("fill in the marked gaps before sending")
    p.status = status
    lead = s.get(Lead, p.lead_id)
    if status == "sent":
        move(s, lead, "proposal")
        lead.next_action, lead.next_action_at = "follow_up_proposal", today() + timedelta(days=3)
    elif status == "declined":
        move(s, lead, "lost", "proposal declined")
    elif status == "accepted":
        move(s, lead, "won")
        lead.next_action, lead.next_action_at = "", None
        proj = Project(lead_id=lead.id, proposal_id=p.id, name=p.title, value=p.total,
                       due=today() + timedelta(days=max(x["days"] for x in p.lines)),
                       tasks=[{"title": d, "done": False} for x in p.lines for d in (x["deliverables"] or [x["name"]])])
        s.add(proj)
        s.flush()
        return proj
    return None


def record_payment(s: Session, proj: Project, amount: int, ref: str) -> None:
    """Revenue is counted when the customer pays, not when they accept."""
    _, created = post(s, kind="revenue", amount=amount, engine="agency", category="project", source="project",
                      external_ref=f"{proj.id}:{clean_text(ref, 60)}", description=proj.name)
    if not created:
        raise ValueError("a payment with this reference is already recorded")
    audit.record(s, "owner", "project.payment", f"project:{proj.id}", amount=amount)


def pipeline(s: Session) -> dict:
    rows = {k: (n, v) for k, n, v in s.execute(select(Lead.stage, func.count(Lead.id), func.coalesce(func.sum(Lead.value), 0)).group_by(Lead.stage))}
    stages = [{"stage": k, "count": rows.get(k, (0, 0))[0], "value": rows.get(k, (0, 0))[1],
               "weighted": round(rows.get(k, (0, 0))[1] * WIN_RATE[k])} for k in STAGES]
    closed = rows.get("won", (0, 0))[0] + rows.get("lost", (0, 0))[0]
    return {"stages": stages, "open_weighted": sum(x["weighted"] for x in stages if x["stage"] not in ("won", "lost")),
            "win_rate_pct": round(100 * rows.get("won", (0, 0))[0] / closed, 1) if closed >= 5 else None}


OSM_KINDS = {"restaurant": '["amenity"="restaurant"]', "cafe": '["amenity"="cafe"]', "clinic": '["amenity"~"clinic|dentist"]',
             "beauty": '["shop"~"beauty|hairdresser"]', "hotel": '["tourism"~"hotel|guest_house"]', "shop": '["shop"]'}


def discovery_query(kind: str, lat: float, lon: float, radius_m: int) -> str:
    if kind not in OSM_KINDS:
        raise ValueError("unknown business type")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180 and 100 <= radius_m <= 10_000):
        raise ValueError("location or radius is out of range")
    # Numbers and a fixed filter only: no user text reaches the query language.
    around = f"(around:{int(radius_m)},{lat:.6f},{lon:.6f})"
    return f'[out:json][timeout:40];nwr{OSM_KINDS[kind]}["name"]{around};out tags center 120;'


@job("crm.discover", "Find local businesses", "ค้นหาธุรกิจในพื้นที่", timeout=120)
def discover_job(ctx):
    """OpenStreetMap (free, ODbL). Only public business listings, and only those with a way to reach them."""
    import json

    p = ctx.payload
    q = discovery_query(p["kind"], p["lat"], p["lon"], p["radius_m"])
    ctx.progress(10, "OpenStreetMap")
    with httpx.Client(timeout=60, headers={"User-Agent": "RevenueOS/0.1"}) as client:
        raw = fetch_public("https://overpass-api.de/api/interpreter", client=client, method="POST", data={"data": q})
    try:
        elements = json.loads(raw)["elements"]
    except (ValueError, KeyError) as e:
        raise RuntimeError("OpenStreetMap returned an unexpected answer") from e
    new = 0
    with ctx.session() as s:
        for e in elements:
            t = e.get("tags", {})
            get = lambda *ks, t=t: next((t[k] for k in ks if t.get(k)), "")  # noqa: E731
            data = {"business": get("name:th", "name"), "phone": get("phone", "contact:phone", "contact:mobile"),
                    "email": get("email", "contact:email"), "website": get("website", "contact:website"),
                    "social": get("contact:facebook", "contact:line", "contact:instagram"),
                    "category": p["kind"], "area": clean_text(p.get("area"), 100)}
            if not data["business"] or not (data["phone"] or data["email"] or data["social"] or data["website"]):
                continue
            if looks_like_injection(" ".join(map(str, data.values()))):
                continue
            _, created = add_lead(s, data, "openstreetmap", f"{e['type']}/{e['id']}")
            new += created
        audit.record(s, "system", "crm.discovered", p["kind"], found=len(elements), new=new)
    return {"found": len(elements), "new": new}


def forget(s: Session, lead: Lead) -> None:
    """Removes personal data on request but keeps a marker, so the same listing is not imported again."""
    if s.scalar(select(Project.id).where(Project.lead_id == lead.id).limit(1)):
        raise PermanentError("this lead has a project; its records are needed for accounting")
    for f in ("contact_name", "phone", "email", "website", "social", "need", "notes", "next_action"):
        setattr(lead, f, "")
    lead.business, lead.do_not_contact, lead.next_action_at, lead.stage = "(removed)", True, None, "lost"
    for a in s.scalars(select(LeadActivity).where(LeadActivity.lead_id == lead.id)):
        s.delete(a)
    rescore(lead)
    audit.record(s, "owner", "lead.forgotten", f"lead:{lead.id}")
