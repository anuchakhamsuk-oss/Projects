"""Decision engine: measure -> analyse -> change one bounded thing -> review -> keep or roll back.

It can only write the fields listed in `_write`, inside fixed limits. It cannot change source code, security
settings, spending limits, publishing rights or accounts. Correlations here are observational; the lab in
`experiments.py` is the tool for causal answers, and the wording of each decision says what was compared.
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import timedelta
from statistics import fmean, median
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..business import finance
from ..business.commerce import PRIOR_CLICKS, affiliate_rank
from ..business.stats import shrunk_mean, welch
from ..config import config
from ..core import approvals, audit, settings
from ..core.db import utcnow
from ..core.events import emit
from ..core.queue import job
from ..models import Account, AffiliateProduct, ContentItem, ContentMetric, Decision, Parameter, Publication

PARAMS = {
    # key: (en, th, default, min, max, max step, engine may change it)
    "min_evidence": ("Posts needed before a comparison counts", "จำนวนโพสต์ขั้นต่ำก่อนเปรียบเทียบ", 6, 4, 30, 2, False),
    "min_lift_pct": ("Smallest improvement worth acting on (%)", "ความต่างขั้นต่ำที่คุ้มจะปรับ (%)", 15, 5, 60, 5, False),
    "weight_step": ("Largest weight change per decision", "ปรับน้ำหนักได้มากสุดต่อครั้ง", 0.25, 0.05, 0.5, 0.1, False),
    "review_days": ("Days before a change is reviewed", "จำนวนวันก่อนทบทวนผล", 14, 7, 60, 7, False),
    "rollback_drop_pct": ("Drop that triggers rollback (%)", "ผลลดลงเท่าไรจึงย้อนกลับ (%)", 15, 5, 50, 5, False),
    **{f"engine_weight:{k}": (f"Priority: {en}", f"ลำดับความสำคัญ: {th}", 1, 0.25, 2, 0.25, True)
       for k, (en, th) in finance.ENGINES.items() if k != "general"},
}


def ensure_parameters(s: Session) -> None:
    have = set(s.scalars(select(Parameter.key)))
    for k, (en, th, d, lo, hi, step, auto) in PARAMS.items():
        if k not in have:
            s.add(Parameter(key=k, title={"en": en, "th": th}, value=d, default=d, minimum=lo, maximum=hi, max_step=step, auto=auto))
    s.flush()


def param(s: Session, key: str) -> float:
    v = s.scalar(select(Parameter.value).where(Parameter.key == key))
    return float(PARAMS[key][2] if v is None else v)


def observations(s: Session, days: int = 120) -> list[dict]:
    """One row per published post, measured at about the same age (day 7, or the latest number before it)."""
    tz = ZoneInfo(config.timezone)
    metrics: dict[int, list[ContentMetric]] = defaultdict(list)
    for m in s.scalars(select(ContentMetric).order_by(ContentMetric.day)):
        metrics[m.publication_id].append(m)
    out = []
    for p, c in s.execute(select(Publication, ContentItem).join(ContentItem, ContentItem.id == Publication.content_id).where(
            Publication.status == "published", Publication.published_at > utcnow() - timedelta(days=days))):
        at = p.published_at.astimezone(tz)
        rows = [m for m in metrics.get(p.id, []) if (m.day - at.date()).days >= 3]
        if not rows:
            continue
        m = min(rows, key=lambda r: abs((r.day - at.date()).days - 7))
        out.append({"id": p.id, "account": p.account_id, "topic": c.topic, "format": c.format, "hour": at.hour,
                    "at": p.published_at, "views": m.views, "log": math.log1p(m.views)})
    return out


# ---- the only writes the engine can make

def _write(s: Session, subject: str, field: str, value) -> None:
    kind, _, key = subject.partition(":")
    if kind == "account":
        a = s.get(Account, int(key))
        st = dict(a.strategy or {})
        if field == "posting_hours" and value and all(isinstance(h, int) and 0 <= h <= 23 for h in value):
            st["posting_hours"] = value
        elif field == "allocation":
            a.allocation = max(0.25, min(2.0, float(value)))
            return
        elif field.startswith(("topic_weights.", "format_weights.")):
            group, name = field.split(".", 1)
            st[group] = {**st.get(group, {}), name: max(0.25, min(2.0, float(value)))}
        else:
            raise PermissionError(f"the decision engine may not change {field}")
        a.strategy = st
    elif kind == "affiliate" and field == "status" and value in ("candidate", "promoted", "paused"):
        s.get(AffiliateProduct, int(key)).status = value
    elif kind == "parameter" and field == "value":
        p = s.scalar(select(Parameter).where(Parameter.key == key))
        if not p.auto or abs(value - p.value) > p.max_step + 1e-9 or not p.minimum <= value <= p.maximum:
            raise PermissionError("outside the limits of this parameter")
        p.value = value
    else:
        raise PermissionError(f"the decision engine may not change {subject}.{field}")


def _read(s: Session, subject: str, field: str):
    kind, _, key = subject.partition(":")
    if kind == "account":
        a = s.get(Account, int(key))
        if field == "allocation":
            return a.allocation
        if "." in field:
            group, name = field.split(".", 1)
            return (a.strategy or {}).get(group, {}).get(name, 1.0)
        return (a.strategy or {}).get(field)
    if kind == "affiliate":
        return s.get(AffiliateProduct, int(key)).status
    return s.scalar(select(Parameter.value).where(Parameter.key == key))


# ---- rules: each yields proposals or records why it could not decide

class Run:
    def __init__(self, s: Session):
        self.s, self.found, self.skipped = s, [], []
        self.min_n, self.lift = int(param(s, "min_evidence")), param(s, "min_lift_pct") / 100
        self.step = param(s, "weight_step")
        self.accounts = {a.id: a for a in s.scalars(select(Account).where(Account.status == "active"))}
        self.obs = [o for o in observations(s) if o["account"] in self.accounts]
        self.by_account: dict[int, list[dict]] = defaultdict(list)
        for o in self.obs:
            self.by_account[o["account"]].append(o)

    def skip(self, rule: str, name: str, en: str, th: str) -> None:
        self.skipped.append({"rule": rule, "subject": name, "en": en, "th": th})

    def propose(self, **kw) -> None:
        self.found.append(kw)


def _pct(x: float) -> str:
    return f"{x * 100:+.0f}%"


def rule_posting_hour(r: Run) -> None:
    for aid, a in r.accounts.items():
        obs, cur = r.by_account[aid], (a.strategy or {}).get("posting_hours") or [19]
        now = [o["log"] for o in obs if o["hour"] in cur]
        groups = defaultdict(list)
        for o in obs:
            if o["hour"] not in cur:
                groups[o["hour"]].append(o["log"])
        ready = {h: v for h, v in groups.items() if len(v) >= r.min_n}
        if len(now) < r.min_n or not ready:
            r.skip("posting_hour", a.name, f"Needs {r.min_n} measured posts at the current time and at another time",
                   f"ต้องมีโพสต์ที่มีสถิติอย่างน้อย {r.min_n} ชิ้น ทั้งเวลาปัจจุบันและเวลาอื่น")
            continue
        base = fmean([o["log"] for o in obs])
        best = max(ready, key=lambda h: shrunk_mean(ready[h], base))
        t = welch(now, ready[best])
        lift = math.expm1(shrunk_mean(ready[best], base) - shrunk_mean(now, base))
        if t["p_value"] >= 0.1 / len(ready) or lift < r.lift:
            r.skip("posting_hour", a.name, "No other posting time is reliably better", "ยังไม่มีเวลาโพสต์อื่นที่ดีกว่าอย่างน่าเชื่อถือ")
            continue
        after = [best] if len(cur) == 1 else sorted([*cur[:-1], best])
        r.propose(rule="posting_hour", subject=f"account:{aid}", name=a.name, field="posting_hours", before=cur, after=after,
                  why={"en": f"Posts at {best:02d}:00 got {_pct(lift)} views compared with the current time",
                       "th": f"โพสต์เวลา {best:02d}:00 ได้ยอดวิว {_pct(lift)} เมื่อเทียบกับเวลาปัจจุบัน"},
                  evidence={"posts_now": len(now), "posts_new": len(ready[best]), "p_value": round(t["p_value"], 4), "comparison": "observational"},
                  expected={"metric": "views_per_post", "lift_pct": round(lift * 100)}, baseline=base)


def _weights(r: Run, dim: str, en_dim: str, th_dim: str) -> None:
    group = f"{dim}_weights"
    for aid, a in r.accounts.items():
        obs, best = r.by_account[aid], None
        groups = defaultdict(list)
        for o in obs:
            groups[o[dim]].append(o["log"])
        tests = [k for k, v in groups.items() if len(v) >= r.min_n and len(obs) - len(v) >= r.min_n]
        if not tests:
            r.skip(f"{dim}_weight", a.name, f"Needs {r.min_n} measured posts in at least two {en_dim}s",
                   f"ต้องมีโพสต์ที่มีสถิติอย่างน้อย {r.min_n} ชิ้น ใน{th_dim}อย่างน้อยสองแบบ")
            continue
        base = fmean([o["log"] for o in obs])
        for k in tests:
            rest = [o["log"] for o in obs if o[dim] != k]
            t = welch(rest, groups[k])
            lift = math.expm1(shrunk_mean(groups[k], base) - shrunk_mean(rest, base))
            cur = (a.strategy or {}).get(group, {}).get(k, 1.0)
            new = round(max(0.25, min(2.0, cur + (r.step if lift > 0 else -r.step))), 2)
            if t["p_value"] < 0.1 / len(tests) and abs(lift) >= r.lift and new != cur and (not best or abs(lift) > abs(best[1])):
                best = (k, lift, t["p_value"], cur, new, len(groups[k]), len(rest))
        if not best:
            r.skip(f"{dim}_weight", a.name, f"No {en_dim} is reliably better or worse", f"ยังไม่มี{th_dim}ที่ดีหรือแย่กว่าอย่างน่าเชื่อถือ")
            continue
        k, lift, p, cur, new, n1, n2 = best
        r.propose(rule=f"{dim}_weight", subject=f"account:{aid}", name=a.name, field=f"{group}.{k}", before=cur, after=new,
                  why={"en": f"'{k}' got {_pct(lift)} views compared with this account's other posts",
                       "th": f"'{k}' ได้ยอดวิว {_pct(lift)} เมื่อเทียบกับโพสต์อื่นของบัญชีนี้"},
                  evidence={"posts": n1, "other_posts": n2, "p_value": round(p, 4), "comparison": "observational"},
                  expected={"metric": "views_per_post", "lift_pct": round(abs(lift) * 100)}, baseline=base)


def rule_topic(r: Run) -> None:
    _weights(r, "topic", "topic", "หัวข้อ")


def rule_format(r: Run) -> None:
    _weights(r, "format", "format", "รูปแบบ")


def _per_hour(s: Session, since) -> dict[int, dict]:
    end = finance.today()
    return {x["key"]: {**x, "per_hour": x["profit"] * 60 / x["minutes"]} for x in finance.by_account(s, since, end)
            if x["key"] and x["minutes"] >= 120}


def rule_allocation(r: Run) -> None:
    vals = {k: v for k, v in _per_hour(r.s, finance.today() - timedelta(days=60)).items() if k in r.accounts}
    if len(vals) < 2:
        r.skip("allocation", "all accounts", "Needs two accounts with money and at least 2 hours of logged time each",
               "ต้องมีอย่างน้อยสองบัญชีที่มีรายรับรายจ่ายและบันทึกเวลาไว้บัญชีละ 2 ชั่วโมงขึ้นไป")
        return
    mid = median(v["per_hour"] for v in vals.values())
    for sign, (aid, v) in ((1, max(vals.items(), key=lambda x: x[1]["per_hour"])), (-1, min(vals.items(), key=lambda x: x[1]["per_hour"]))):
        a, gap = r.accounts[aid], v["per_hour"] - mid
        new = round(max(0.25, min(2.0, a.allocation + sign * r.step)), 2)
        if abs(gap) < max(1000, abs(mid) * r.lift) or new == a.allocation or gap * sign <= 0:
            continue
        word = ("more", "มากกว่า") if sign > 0 else ("less", "น้อยกว่า")
        r.propose(rule="allocation", subject=f"account:{aid}", name=a.name, field="allocation", before=a.allocation, after=new,
                  why={"en": f"Earns {abs(gap) / 100:,.0f} THB {word[0]} per hour of work than the middle account",
                       "th": f"ทำกำไรต่อชั่วโมงทำงาน{word[1]}บัญชีกลาง {abs(gap) / 100:,.0f} บาท"},
                  evidence={"profit_satang": v["profit"], "minutes": v["minutes"], "per_hour_satang": round(v["per_hour"]),
                            "median_per_hour_satang": round(mid), "days": 60},
                  expected={"metric": "profit_per_hour"}, baseline=v["per_hour"])


def rule_affiliate(r: Run) -> None:
    ranked = [p for p in affiliate_rank(r.s) if p["clicks"] >= PRIOR_CLICKS]
    if len(ranked) < 3:
        r.skip("affiliate", "products", f"Needs 3 products with {PRIOR_CLICKS} measured clicks each",
               f"ต้องมีสินค้า 3 รายการที่มีคลิกจริงรายการละ {PRIOR_CLICKS} ครั้ง")
        return
    mid = median(p["expected_per_100_clicks"] for p in ranked)
    for p in ranked:
        epc = p["expected_per_100_clicks"]
        after = "paused" if epc < 0.35 * mid else "promoted" if epc > 1.4 * mid else None
        if after and after != p["status"]:
            en, th = ("far below", "ต่ำกว่า") if after == "paused" else ("well above", "สูงกว่า")
            r.propose(rule="affiliate", subject=f"affiliate:{p['id']}", name=p["name"], field="status", before=p["status"], after=after,
                      why={"en": f"Earns {epc / 100:,.2f} THB per 100 clicks, {en} the middle product ({mid / 100:,.2f})",
                           "th": f"ได้ {epc / 100:,.2f} บาทต่อ 100 คลิก {th}สินค้ากลาง ({mid / 100:,.2f}) อย่างชัดเจน"},
                      evidence={"clicks": p["clicks"], "orders": p["orders"], "commission_satang": p["commission"]},
                      expected={"metric": "commission_per_click"}, baseline=epc / 100)


def rule_engine_priority(r: Run) -> None:
    """Moves attention between business engines. Always needs the owner's approval."""
    end = finance.today()
    for g in finance.grouped(r.s, end - timedelta(days=59), end, finance.Transaction.engine):
        key = f"engine_weight:{g['key']}"
        if key not in PARAMS or g["expense"] < 50_000 or g["revenue"] >= g["expense"] * 0.5:
            continue
        cur = param(r.s, key)
        new = round(max(0.25, cur - 0.25), 2)
        if new == cur:
            continue
        en, th = finance.ENGINES[g["key"]]
        r.propose(rule="engine_priority", subject=f"parameter:{key}", name=en, name_th=th, field="value", before=cur, after=new, approval=True,
                  why={"en": f"{en} earned {g['revenue'] / 100:,.0f} THB against {g['expense'] / 100:,.0f} THB of costs in 60 days",
                       "th": f"{th} มีรายได้ {g['revenue'] / 100:,.0f} บาท เทียบกับต้นทุน {g['expense'] / 100:,.0f} บาท ใน 60 วัน"},
                  evidence={"revenue_satang": g["revenue"], "expense_satang": g["expense"], "days": 60},
                  expected={"metric": "engine_profit"}, baseline=g["profit"] / 60)


RULES = [rule_posting_hour, rule_topic, rule_format, rule_allocation, rule_affiliate, rule_engine_priority]


def _busy(s: Session, rule: str, subject: str, field: str, review: int) -> bool:
    """One open change per account at a time, so that its effect can be told apart; then a cooldown."""
    q = select(Decision).where(Decision.subject == subject)
    for d in s.scalars(q):
        if d.status in ("applied", "proposed"):
            return True
        if d.change["field"] == field and d.closed_at and d.closed_at > utcnow() - timedelta(days=review):
            return True
    return False


def run(s: Session) -> dict:
    ensure_parameters(s)
    r = Run(s)
    for rule in RULES:
        rule(r)
    review, drop = int(param(s, "review_days")), param(s, "rollback_drop_pct")
    autonomy, made = settings.get(s, "engine_autonomy"), []
    for x in r.found:
        if _busy(s, x["rule"], x["subject"], x["field"], review):
            continue
        d = Decision(rule=x["rule"], subject=x["subject"], subject_name=x["name"], change={"field": x["field"], "before": x["before"], "after": x["after"]},
                     why=x["why"], evidence=x["evidence"], expected=x["expected"], baseline=x["baseline"], status="proposed",
                     rollback_when={"drop_pct": drop, "after_days": review,
                                    "en": f"Undone if the result is {drop:g}% or more below the baseline after {review} days",
                                    "th": f"ย้อนกลับถ้าผลลดลงจากค่าฐาน {drop:g}% ขึ้นไป หลังผ่านไป {review} วัน"})
        s.add(d)
        s.flush()
        if x.get("approval") or not autonomy:
            approvals.request(s, "decision.apply", f"{x['name']}: {x['why']['en']}", f"{x.get('name_th', x['name'])}: {x['why']['th']}",
                              {"decision_id": d.id, "change": d.change}, by="decision-engine", risk="medium")
        else:
            apply(s, d, "decision-engine")
        made.append(d.id)
    emit(s, "decisions")
    return {"observations": len(r.obs), "decisions": made, "skipped": r.skipped}


def apply(s: Session, d: Decision, actor: str) -> None:
    if d.status != "proposed":
        raise ValueError(f"this decision is already {d.status}")
    if _read(s, d.subject, d.change["field"]) != d.change["before"]:
        d.status, d.closed_at, d.outcome = "rejected", utcnow(), {"verdict": "superseded"}
        return
    _write(s, d.subject, d.change["field"], d.change["after"])
    d.status, d.review_at = "applied", utcnow() + timedelta(days=d.rollback_when["after_days"])
    audit.record(s, actor, "decision.applied", d.subject, decision=d.id, **d.change)
    emit(s, "decisions", id=d.id)


def _reject(s: Session, payload: dict) -> None:
    d = s.get(Decision, payload["decision_id"])
    if d and d.status == "proposed":
        d.status, d.closed_at = "rejected", utcnow()


@approvals.executor("decision.apply", on_reject=_reject)
def _approved(s: Session, payload: dict) -> None:
    d = s.get(Decision, payload["decision_id"])
    if d.change != payload["change"]:
        raise ValueError("the decision changed after approval was requested")
    apply(s, d, "owner")


def roll_back(s: Session, d: Decision, actor: str, reason: str) -> None:
    if d.status not in ("applied", "confirmed"):
        raise ValueError(f"a {d.status} decision cannot be undone")
    if _read(s, d.subject, d.change["field"]) == d.change["after"]:
        kind, _, key = d.subject.partition(":")
        if kind == "parameter":
            s.scalar(select(Parameter).where(Parameter.key == key)).value = d.change["before"]
        else:
            _write(s, d.subject, d.change["field"], d.change["before"])
    d.status, d.closed_at = "rolled_back", utcnow()
    d.outcome = {**(d.outcome or {}), "reason": reason}
    audit.record(s, actor, "decision.rolled_back", d.subject, decision=d.id, reason=reason)
    emit(s, "decisions", id=d.id)


def _measure(s: Session, d: Decision, obs: list[dict], applied_at) -> tuple[float | None, int, float]:
    """(relative change, sample, actual value) since the change."""
    if d.expected["metric"] == "views_per_post":
        v = [o["log"] for o in obs if f"account:{o['account']}" == d.subject and o["at"] >= applied_at]
        return (math.expm1(fmean(v) - d.baseline), len(v), fmean(v)) if len(v) >= 3 else (None, len(v), 0)
    days = max(1, (utcnow() - applied_at).days)
    start = finance.today() - timedelta(days=days)
    if d.expected["metric"] == "profit_per_hour":
        v = _per_hour(s, start).get(int(d.subject.split(":")[1]))
        return ((v["per_hour"] - d.baseline) / max(1, abs(d.baseline)), 1, v["per_hour"]) if v else (None, 0, 0)
    if d.expected["metric"] == "engine_profit":
        eng = d.subject.rsplit(":", 1)[1]
        g = next((x for x in finance.grouped(s, start, finance.today(), finance.Transaction.engine) if x["key"] == eng), None)
        now = (g["profit"] if g else 0) / days
        return (now - d.baseline) / max(1, abs(d.baseline)), 1, now
    if d.change["after"] == "paused":
        return 0.0, 0, 0
    p = next((x for x in affiliate_rank(s) if f"affiliate:{x['id']}" == d.subject), None)
    now = p["expected_per_100_clicks"] / 100 if p else 0
    return (now - d.baseline) / max(0.01, d.baseline), p["clicks"] if p else 0, now


def review(s: Session) -> dict:
    out = {"confirmed": 0, "rolled_back": 0, "waiting": 0}
    due = s.scalars(select(Decision).where(Decision.status == "applied", Decision.review_at <= utcnow())).all()
    obs = observations(s) if due else []
    for d in due:
        applied_at = d.review_at - timedelta(days=d.rollback_when["after_days"] + 7 * d.outcome.get("extensions", 0))
        change, n, actual = _measure(s, d, obs, applied_at)
        if change is None:
            ext = d.outcome.get("extensions", 0)
            if ext < 3:
                d.outcome, d.review_at = {"verdict": "waiting_for_data", "extensions": ext + 1, "sample": n}, d.review_at + timedelta(days=7)
                out["waiting"] += 1
            else:
                d.outcome = {"verdict": "inconclusive", "sample": n}
                roll_back(s, d, "decision-engine", "no evidence that the change helped")
                out["rolled_back"] += 1
            continue
        d.outcome = {"change_pct": round(change * 100, 1), "sample": n, "actual": round(actual, 3), "baseline": round(d.baseline, 3),
                     "verdict": "better" if change > 0.02 else "worse" if change < -0.02 else "same"}
        if change * 100 <= -d.rollback_when["drop_pct"]:
            roll_back(s, d, "decision-engine", f"result fell {abs(change) * 100:.0f}% below the baseline")
            out["rolled_back"] += 1
        else:
            d.status, d.closed_at = "confirmed", utcnow()
            audit.record(s, "decision-engine", "decision.confirmed", d.subject, decision=d.id, **d.outcome)
            out["confirmed"] += 1
    emit(s, "decisions")
    return out


@job("decisions.run", "Run the decision engine", "ประมวลผลเครื่องมือตัดสินใจ")
def decisions_job(ctx):
    with ctx.session() as s:
        reviewed = review(s)
        return {"reviewed": reviewed, **run(s)}
