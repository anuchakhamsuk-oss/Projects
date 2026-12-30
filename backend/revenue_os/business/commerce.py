"""Affiliate, digital-product and shop engines."""

from __future__ import annotations

import math
import re
import secrets
import shutil
import zipfile
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core import audit
from ..core.alerts import raise_alert, resolve
from ..core.events import emit
from ..core.queue import PermanentError, job
from ..core.safety import check_url, clean_text, safe_filename
from ..core.workflows import trigger
from ..models import (
    Account,
    AffiliateLink,
    AffiliateProduct,
    AffiliateStat,
    Asset,
    DigitalOrder,
    DigitalProduct,
    ShopOrder,
    ShopProduct,
)
from .finance import post, today

# ---------------------------------------------------------------- affiliate

PRIOR_CLICKS = 200  # how many real clicks it takes for measurements to outweigh the owner's estimate


def affiliate_rank(s: Session) -> list[dict]:
    """Expected commission per 100 clicks: the owner's estimate, corrected by measured clicks as they arrive."""
    stats = {pid: (c, o, m) for pid, c, o, m in s.execute(
        select(AffiliateLink.product_id, func.sum(AffiliateStat.clicks), func.sum(AffiliateStat.orders), func.sum(AffiliateStat.commission))
        .join(AffiliateStat, AffiliateStat.link_id == AffiliateLink.id).group_by(AffiliateLink.product_id))}
    out = []
    for p in s.scalars(select(AffiliateProduct)):
        per_order = p.price * p.commission_pct / 100 * (1 - p.refund_pct / 100)
        prior = per_order * p.est_conversion_pct / 100
        clicks, orders, commission = stats.get(p.id, (0, 0, 0))
        epc = (commission + prior * PRIOR_CLICKS) / (clicks + PRIOR_CLICKS)
        trust = 1.0
        if p.rating is not None:
            trust *= max(0.3, min(1.05, (p.rating - 3) / 1.8))
        if p.sold is not None:
            trust *= 0.75 + 0.25 * min(1, math.log10(p.sold + 1) / 3)
        out.append({"id": p.id, "name": p.name, "network": p.network, "category": p.category, "url": p.url, "price": p.price,
                    "commission_pct": p.commission_pct, "status": p.status, "facts": p.facts, "rating": p.rating, "sold": p.sold,
                    "commission_per_order": round(per_order), "clicks": clicks, "orders": orders, "commission": commission,
                    "conversion_pct": round(100 * orders / clicks, 2) if clicks else None,
                    "expected_per_100_clicks": round(epc * 100), "score": round(epc * 100 * trust),
                    "basis": "measured" if clicks >= PRIOR_CLICKS else "mixed" if clicks else "estimate"})
    return sorted(out, key=lambda x: -x["score"])


def make_link(s: Session, p: AffiliateProduct, account_id: int | None, content_id: int | None, url: str) -> AffiliateLink:
    check_url(url or p.url, resolve=False)
    code = f"ros{secrets.token_hex(4)}"
    link = AffiliateLink(product_id=p.id, account_id=account_id, content_id=content_id, code=code, url=url or p.url)
    s.add(link)
    s.flush()
    return link


def save_affiliate_stat(s: Session, link: AffiliateLink, day, clicks: int, orders: int, commission: int) -> None:
    if min(clicks, orders, commission) < 0:
        raise ValueError("clicks, orders and commission cannot be negative")
    row = s.scalar(select(AffiliateStat).where(AffiliateStat.link_id == link.id, AffiliateStat.day == day))
    if row is None:
        row = AffiliateStat(link_id=link.id, day=day)
        s.add(row)
    elif row.commission != commission and row.commission:
        # A corrected report replaces the ledger row rather than adding a second one.
        from ..models import Transaction

        old = s.scalar(select(Transaction).where(Transaction.source == "affiliate", Transaction.external_ref == f"{link.code}:{day}"))
        if old:
            s.delete(old)
            s.flush()
    row.clicks, row.orders, row.commission = clicks, orders, commission
    s.flush()
    if commission:
        p = s.get(AffiliateProduct, link.product_id)
        post(s, kind="revenue", amount=commission, engine="affiliate", category="commission", day=day, source="affiliate",
             external_ref=f"{link.code}:{day}", account_id=link.account_id, content_id=link.content_id, description=p.name)


# ---------------------------------------------------------------- digital products

def digital_order(s: Session, data: dict) -> tuple[DigitalOrder, bool]:
    ref = clean_text(data.get("order_ref"), 80)
    if not ref:
        raise ValueError("order reference is required")
    old = s.scalar(select(DigitalOrder).where(DigitalOrder.order_ref == ref))
    if old:
        return old, False
    p = s.get(DigitalProduct, data["product_id"])
    if not p:
        raise ValueError("product not found")
    amount = data.get("amount") if data.get("amount") is not None else p.price
    o = DigitalOrder(product_id=p.id, order_ref=ref, amount=amount, fee=data.get("fee") or 0,
                     buyer_name=clean_text(data.get("buyer_name"), 120), buyer_contact=clean_text(data.get("buyer_contact"), 160))
    s.add(o)
    s.flush()
    if data.get("paid"):
        mark_paid(s, o)
    return o, True


def mark_paid(s: Session, o: DigitalOrder) -> None:
    if o.status != "pending":
        raise ValueError(f"this order is already {o.status}")
    p = s.get(DigitalProduct, o.product_id)
    o.status = "paid"
    if p.license_keys and not o.license_key:
        o.license_key = "-".join(secrets.token_hex(2).upper() for _ in range(5))
    if o.amount:
        post(s, kind="revenue", amount=o.amount, engine="digital", category="product", source="digital", external_ref=o.order_ref, description=p.name)
    if o.fee:
        post(s, kind="expense", amount=o.fee, engine="digital", category="fees", source="digital-fee", external_ref=o.order_ref, description=p.name)
    audit.record(s, "owner", "order.paid", f"digital:{o.id}", amount=o.amount)
    trigger(s, "order.paid", order_id=o.id)


def refund(s: Session, o: DigitalOrder) -> None:
    if o.status not in ("paid", "prepared", "delivered"):
        raise ValueError("only a paid order can be refunded")
    o.status = "refunded"
    if o.amount:
        post(s, kind="expense", amount=o.amount, engine="digital", category="refund", source="digital-refund", external_ref=o.order_ref)
    audit.record(s, "owner", "order.refunded", f"digital:{o.id}", amount=o.amount)


@job("digital.prepare_delivery", "Prepare an order for delivery", "เตรียมส่งมอบสินค้าดิจิทัล", resource="light")
def deliver_job(ctx):
    with ctx.session(readonly=True) as s:
        o = s.get(DigitalOrder, ctx.payload["order_id"])
        p = s.get(DigitalProduct, o.product_id) if o else None
        a = s.get(Asset, p.asset_id) if p and p.asset_id else None
    if not o or o.status != "paid":
        raise PermanentError("this order is not waiting for delivery")
    if not a:
        with ctx.session() as s:
            raise_alert(s, "digital_no_file", f"'{p.name}' has no file to deliver", f"'{p.name}' ยังไม่มีไฟล์ให้ส่งมอบ", key=str(p.id))
        raise PermanentError("attach a file to the product, then retry this task")
    folder = ctx.config.outbox_dir / "orders"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{safe_filename(o.order_ref)}.zip"
    tmp = out.with_suffix(".partial")
    note = f"{p.name}\nOrder: {o.order_ref}\n" + (f"License key: {o.license_key}\n" if o.license_key else "")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(ctx.config.media_dir / a.path, a.filename)
        z.writestr("README.txt", note)
    shutil.move(tmp, out)
    key = f"\nรหัสไลเซนส์ / License key: {o.license_key}" if o.license_key else ""
    with ctx.session() as s:
        row = s.get(DigitalOrder, o.id)
        row.status = "prepared"
        row.delivery = {"file": str(out), "message": f"ขอบคุณที่สั่งซื้อ {p.name} ครับ (คำสั่งซื้อ {o.order_ref})\nไฟล์แนบพร้อมใช้งานแล้ว{key}"}
        resolve(s, "digital_no_file", str(p.id))
        emit(s, "products", id=o.id)
    return {"file": str(out)}


# ---------------------------------------------------------------- shop

SHOP_STATUS = {"to_ship": {"shipped", "cancelled"}, "shipped": {"completed", "returned"}, "completed": {"returned"}, "cancelled": set(), "returned": set()}


def shop_order(s: Session, data: dict) -> tuple[ShopOrder, bool]:
    p = s.scalar(select(ShopProduct).where(ShopProduct.sku == str(data["sku"]).strip()))
    if not p:
        raise ValueError(f"unknown SKU '{data['sku']}'")
    ref, status = clean_text(data.get("order_ref"), 80), data.get("status") or "to_ship"
    if not ref:
        raise ValueError("order reference is required")
    if status not in SHOP_STATUS:
        raise ValueError(f"unknown status '{status}'")
    qty = int(data.get("qty") or 1)
    if qty < 1:
        raise ValueError("quantity must be at least 1")
    old = s.scalar(select(ShopOrder).where(ShopOrder.order_ref == ref, ShopOrder.product_id == p.id))
    if old:
        if status != old.status:
            _advance(s, old, p, status)
        return old, False
    amount = data["amount"] if data.get("amount") is not None else p.price * qty
    o = ShopOrder(order_ref=ref, product_id=p.id, day=data.get("day") or today(), qty=qty, amount=amount, status="to_ship",
                  fees=data["fees"] if data.get("fees") is not None else round(amount * p.fee_pct / 100),
                  shipping=data.get("shipping") or 0, cost=p.cost * qty)
    s.add(o)
    p.stock -= qty
    s.flush()
    _advance(s, o, p, status)
    stock_check(s, p)
    emit(s, "shop")
    return o, True


def _advance(s: Session, o: ShopOrder, p: ShopProduct, status: str) -> None:
    """Walks the real path to the reported status, so stock and ledger effects happen exactly once."""
    if status == o.status:
        return
    path = {"shipped": ["shipped"], "completed": ["shipped", "completed"], "cancelled": ["cancelled"], "returned": ["shipped", "completed", "returned"]}[status]
    if o.status in path:
        path = path[path.index(o.status) + 1:]
    for step in path:
        if step not in SHOP_STATUS[o.status]:
            raise ValueError(f"order {o.order_ref} is {o.status} and cannot become {status}")
        o.status = step
        args = {"engine": "ecommerce", "source": "shop", "day": o.day, "account_id": p.account_id, "description": p.name}
        if step == "completed":
            for kind, cat, amt in (("revenue", "sales", o.amount), ("expense", "goods", o.cost), ("expense", "fees", o.fees),
                                   ("expense", "shipping", o.shipping)):
                if amt:
                    post(s, kind=kind, category=cat, amount=amt, external_ref=f"{o.order_ref}:{p.id}:{cat}", **args)
        elif step == "cancelled":
            p.stock += o.qty
        elif step == "returned" and o.amount:
            # Goods are not put back automatically: a person has to check their condition.
            post(s, kind="expense", category="refund", amount=o.amount, external_ref=f"{o.order_ref}:{p.id}:refund", **args)


def velocity(s: Session, days: int = 30) -> dict[int, float]:
    since = today() - timedelta(days=days)
    return {pid: q / days for pid, q in s.execute(select(ShopOrder.product_id, func.sum(ShopOrder.qty)).where(
        ShopOrder.day > since, ShopOrder.status.not_in(("cancelled", "returned"))).group_by(ShopOrder.product_id))}


def stock_check(s: Session, p: ShopProduct) -> None:
    if p.is_demo:
        return
    if p.status == "active" and p.stock <= p.reorder_point:
        raise_alert(s, "low_stock", f"Low stock: {p.name}", f"สินค้าใกล้หมด: {p.name}", detail=f"{p.stock} left", key=p.sku)
    else:
        resolve(s, "low_stock", p.sku)


def shop_products(s: Session) -> list[dict]:
    vel = velocity(s)
    sold = {pid: (q, r) for pid, q, r in s.execute(select(ShopOrder.product_id, func.sum(ShopOrder.qty), func.sum(
        ShopOrder.amount - ShopOrder.cost - ShopOrder.fees - ShopOrder.shipping)).where(ShopOrder.status == "completed").group_by(ShopOrder.product_id))}
    names = dict(s.execute(select(Account.id, Account.name)).all())
    out = []
    for p in s.scalars(select(ShopProduct).order_by(ShopProduct.name)):
        v = vel.get(p.id, 0)
        unit = p.price - p.cost - round(p.price * p.fee_pct / 100)
        need = math.ceil(v * (p.lead_days + 14)) + p.reorder_point - p.stock
        out.append({"id": p.id, "sku": p.sku, "name": p.name, "description": p.description, "price": p.price, "cost": p.cost, "fee_pct": p.fee_pct,
                    "stock": p.stock, "reorder_point": p.reorder_point, "lead_days": p.lead_days, "status": p.status, "account_id": p.account_id,
                    "account": names.get(p.account_id), "unit_profit": unit, "margin_pct": round(100 * unit / p.price, 1) if p.price else None,
                    "sold_per_day": round(v, 2), "days_left": round(p.stock / v) if v and p.stock > 0 else (0 if p.stock <= 0 else None),
                    "reorder_qty": max(0, need) if v or p.stock <= p.reorder_point else 0, "sold": sold.get(p.id, (0, 0))[0], "profit": sold.get(p.id, (0, 0))[1]})
    return out


REPLIES = {
    "shipping": (r"ส่ง|พัสดุ|เลขพัสดุ|ถึงเมื่อไหร่|ship|track|deliver",
                 "สวัสดีครับ คำสั่งซื้อ{ref} สถานะตอนนี้: {status} 【ใส่เลขพัสดุหรือวันที่คาดว่าจะถึง】 ขอบคุณที่รอนะครับ"),
    "stock": (r"มีของ|เหลือ|สต็อก|พร้อมส่ง|stock|available", "สวัสดีครับ {product} ตอนนี้{stock} สั่งซื้อผ่านหน้าร้านได้เลยครับ"),
    "return": (r"คืน|เปลี่ยน|เสีย|ชำรุด|แตก|ผิด|refund|return|broken|damag",
               "ขออภัยในความไม่สะดวกครับ รบกวนส่งรูปสินค้าและเลขคำสั่งซื้อ แล้วกดคืนสินค้าในแอปได้เลย ทางร้านจะตรวจสอบและตอบกลับ【ระบุเวลา】ครับ"),
    "price": (r"ราคา|ลด|โปร|ส่วนลด|price|discount", "สวัสดีครับ {product} ราคา {price} บาทครับ 【ใส่โปรโมชันถ้ามี】"),
}


def reply_draft(s: Session, message: str, sku: str = "", order_ref: str = "") -> dict:
    """Drafts only. The customer's message is matched against keywords and never executed or forwarded."""
    text = clean_text(message, 1500)
    p = s.scalar(select(ShopProduct).where(ShopProduct.sku == sku)) if sku else None
    o = s.scalar(select(ShopOrder).where(ShopOrder.order_ref == order_ref)) if order_ref else None
    if o and not p:
        p = s.get(ShopProduct, o.product_id)
    topic = next((k for k in ("return", "shipping", "stock", "price") if re.search(REPLIES[k][0], text, re.I)), None)
    if not topic:
        return {"topic": "other", "reply": "สวัสดีครับ ขอบคุณที่ติดต่อเข้ามา 【ตอบคำถามของลูกค้าที่นี่】"}
    status = {"to_ship": "กำลังเตรียมจัดส่ง", "shipped": "จัดส่งแล้ว", "completed": "ส่งสำเร็จ", "cancelled": "ยกเลิกแล้ว", "returned": "คืนสินค้าแล้ว"}
    return {"topic": topic, "reply": REPLIES[topic][1].format(
        ref=f" {o.order_ref}" if o else "", status=status[o.status] if o else "【สถานะ】", product=p.name if p else "【ชื่อสินค้า】",
        stock=("มีพร้อมส่ง" if p.stock > 0 else "สินค้าหมดชั่วคราว") if p else "【สถานะสต็อก】", price=f"{p.price / 100:,.2f}" if p else "【ราคา】")}
