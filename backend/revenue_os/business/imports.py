"""CSV imports. Every row is validated; a preview changes nothing; importing a file twice adds nothing."""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import audit
from ..core.workflows import trigger
from ..models import Account, AffiliateLink, AffiliateProduct, DigitalProduct, Publication, ShopProduct
from . import accounts, commerce, crm, finance, publishing


def money(v: str, required: bool = True) -> int | None:
    t = re.sub(r"[฿,\s]|THB|บาท", "", v or "", flags=re.I)
    if not t:
        if required:
            raise ValueError("amount is missing")
        return None
    if not re.fullmatch(r"-?\d+(\.\d{1,4})?", t):
        raise ValueError(f"'{v}' is not an amount")
    from decimal import ROUND_HALF_UP, Decimal

    return int((Decimal(t) * 100).quantize(Decimal(1), ROUND_HALF_UP))


def number(v: str, kind=int):
    t = re.sub(r"[,%\s]", "", v or "")
    try:
        return None if not t else kind(float(t))
    except ValueError as e:
        raise ValueError(f"'{v}' is not a number") from e


def day(v: str) -> date:
    v = (v or "").strip()
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            d = datetime.strptime(v, f).date()
        except ValueError:
            continue
        return d.replace(year=d.year - 543) if d.year > 2400 else d  # Buddhist-era years
    raise ValueError(f"'{v}' is not a date (use YYYY-MM-DD or DD/MM/YYYY)")


def _account(s: Session, r: dict) -> Account | None:
    if not r.get("platform_account_id"):
        return None
    a = s.scalar(select(Account).where(Account.platform == r.get("platform", "").lower(), Account.platform_account_id == r["platform_account_id"]))
    if not a:
        raise ValueError(f"account {r.get('platform')}:{r['platform_account_id']} is not registered")
    return a


def imp_accounts(s, r):
    return accounts.register(s, r)[1]


def imp_transactions(s, r):
    a = _account(s, r)
    ref = r.get("reference")
    return finance.post(s, kind=r["kind"].lower(), amount=money(r["amount"]), engine=(r.get("engine") or "general").lower(), day=day(r["date"]),
                        category=r.get("category") or "other", description=r.get("description", ""), account_id=a.id if a else None,
                        source="import", external_ref=ref)[1]


def imp_account_metrics(s, r):
    a = _account(s, r)
    if not a:
        raise ValueError("platform and platform_account_id are required")
    accounts.save_metric(s, a.id, day(r["date"]), {k: number(r.get(k, ""), float if k.endswith("pct") else int) for k in accounts.METRIC_FIELDS}, "import")
    return True


def imp_content_metrics(s, r):
    p = s.get(Publication, number(r.get("publication_id", ""))) if r.get("publication_id") else \
        s.scalar(select(Publication).where(Publication.url == r.get("url", ""), Publication.url != ""))
    if not p:
        raise ValueError("no publication with this id or URL")
    publishing.save_content_metric(s, p.id, day(r["date"]), {k: number(r.get(k, ""), float if k.endswith("pct") else int) for k in publishing.CONTENT_FIELDS}, "import")
    return True


def imp_leads(s, r):
    return crm.add_lead(s, {**r, "budget": money(r.get("budget", ""), False)}, "import", r.get("reference") or None)[1]


def imp_affiliate_products(s, r):
    old = s.scalar(select(AffiliateProduct).where(AffiliateProduct.url == r["url"]))
    p = old or AffiliateProduct(url=commerce.check_url(r["url"], resolve=False), name="", price=0, commission_pct=0)
    p.name, p.price, p.commission_pct = commerce.clean_text(r["name"], 160), money(r["price"]), number(r["commission_pct"], float)
    if not p.name or not 0 < p.commission_pct <= 90:
        raise ValueError("name and a commission between 0 and 90% are required")
    p.network, p.category = r.get("network") or "shopee", r.get("category", "")
    p.rating, p.sold = number(r.get("rating", ""), float), number(r.get("sold", ""))
    s.add(p)
    s.flush()
    return old is None


def imp_affiliate_stats(s, r):
    link = s.scalar(select(AffiliateLink).where(AffiliateLink.code == r["code"]))
    if not link:
        raise ValueError(f"unknown link code '{r['code']}'")
    commerce.save_affiliate_stat(s, link, day(r["date"]), number(r.get("clicks", "")) or 0, number(r.get("orders", "")) or 0, money(r.get("commission", ""), False) or 0)
    return True


def imp_shop_products(s, r):
    a = _account(s, {**r, "platform": r.get("platform") or "shopee"})
    old = s.scalar(select(ShopProduct).where(ShopProduct.sku == r["sku"]))
    p = old or ShopProduct(sku=r["sku"], name="", price=0)
    if not r["sku"] or not r["name"]:
        raise ValueError("sku and name are required")
    p.name, p.price = commerce.clean_text(r["name"], 200), money(r["price"])
    for f, v in (("cost", money(r.get("cost", ""), False)), ("fee_pct", number(r.get("fee_pct", ""), float)), ("stock", number(r.get("stock", ""))),
                 ("reorder_point", number(r.get("reorder_point", ""))), ("lead_days", number(r.get("lead_days", ""))), ("account_id", a.id if a else None)):
        if v is not None:
            setattr(p, f, v)
    s.add(p)
    s.flush()
    commerce.stock_check(s, p)
    return old is None


def imp_shop_orders(s, r):
    return commerce.shop_order(s, {"sku": r["sku"], "order_ref": r["order_ref"], "day": day(r["date"]), "qty": number(r.get("qty", "")) or 1,
                                   "amount": money(r.get("amount", ""), False), "fees": money(r.get("fees", ""), False),
                                   "shipping": money(r.get("shipping", ""), False), "status": (r.get("status") or "to_ship").lower()})[1]


def imp_digital_orders(s, r):
    p = s.scalar(select(DigitalProduct).where(DigitalProduct.name == r["product"]))
    if not p:
        raise ValueError(f"no digital product named '{r['product']}'")
    return commerce.digital_order(s, {"product_id": p.id, "order_ref": r["order_ref"], "amount": money(r.get("amount", ""), False), "fee": money(r.get("fee", ""), False),
                                      "buyer_name": r.get("buyer_name"), "buyer_contact": r.get("buyer_contact"),
                                      "paid": (r.get("paid") or "yes").lower() in ("yes", "true", "1", "paid", "ชำระแล้ว")})[1]


KINDS: dict = {
    "accounts": (imp_accounts, ["platform", "platform_account_id", "name"], ["handle", "owner_email", "niche", "language", "notes"]),
    "transactions": (imp_transactions, ["date", "kind", "amount"], ["engine", "category", "description", "platform", "platform_account_id", "reference"]),
    "account_metrics": (imp_account_metrics, ["platform", "platform_account_id", "date"], list(accounts.METRIC_FIELDS)),
    "content_metrics": (imp_content_metrics, ["date"], ["publication_id", "url", *publishing.CONTENT_FIELDS]),
    "leads": (imp_leads, ["business"], ["contact_name", "phone", "email", "website", "social", "category", "area", "need", "budget", "reference"]),
    "affiliate_products": (imp_affiliate_products, ["name", "url", "price", "commission_pct"], ["network", "category", "rating", "sold"]),
    "affiliate_stats": (imp_affiliate_stats, ["code", "date"], ["clicks", "orders", "commission"]),
    "shop_products": (imp_shop_products, ["sku", "name", "price"], ["cost", "fee_pct", "stock", "reorder_point", "lead_days", "platform_account_id"]),
    "shop_orders": (imp_shop_orders, ["order_ref", "sku", "date"], ["qty", "amount", "fees", "shipping", "status"]),
    "digital_orders": (imp_digital_orders, ["product", "order_ref"], ["amount", "fee", "buyer_name", "buyer_contact", "paid"]),
}


def decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp874"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("save the file as UTF-8 CSV and try again")


def run(s: Session, kind: str, raw: bytes, preview: bool) -> dict:
    fn, required, _ = KINDS[kind]
    text = decode(raw)
    try:
        dialect = csv.Sniffer().sniff(text[:4000], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    cols = [re.sub(r"\s+", "_", (c or "").strip().lower()) for c in reader.fieldnames or []]
    missing = [c for c in required if c not in cols]
    if missing:
        raise ValueError(f"missing column(s): {', '.join(missing)}")
    reader.fieldnames = cols
    added = same = 0
    errors: list[dict] = []
    for i, row in enumerate(reader, start=2):
        if i > 20_001:
            raise ValueError("import at most 20,000 rows at a time")
        r = {k: (v or "").strip() for k, v in row.items() if isinstance(k, str) and not isinstance(v, list)}
        if not any(r.values()):
            continue
        sp = s.begin_nested()
        try:
            if fn(s, r):
                added += 1
            else:
                same += 1
            sp.commit()
        except (ValueError, KeyError) as e:
            sp.rollback()
            errors.append({"line": i, "error": str(e)[:200]})
    if not preview and added:
        audit.record(s, "owner", "import.completed", kind, added=added, unchanged=same, errors=len(errors))
        if kind.endswith("metrics"):
            trigger(s, "metrics.imported")
    return {"kind": kind, "preview": preview, "added": added, "unchanged": same, "errors": errors[:100], "error_count": len(errors)}
