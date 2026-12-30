"""Experiment lab: fixed sample size decided up front, one analysis at the end, automatic stop at limits."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..business.stats import sample_size, two_proportion
from ..core import audit, budget
from ..core.db import utcnow
from ..core.events import emit
from ..core.queue import job
from ..core.safety import clean_text
from ..models import Experiment, Opportunity


def create(s: Session, data: dict) -> Experiment:
    names = [clean_text(n, 80) for n in data["variants"]]
    if len(names) != len(set(names)) or not 2 <= len(names) <= 4 or not all(names):
        raise ValueError("an experiment needs 2 to 4 variants with different names")
    if data.get("budget"):
        budget.authorize(s, "experiment", data["budget"], data["name"])
    base, lift = data.get("base_rate_pct") or 0, data.get("min_lift_pct") or 0
    n = sample_size(base / 100, lift / 100) if base and lift else data.get("min_sample") or 100
    e = Experiment(name=clean_text(data["name"], 120), hypothesis=clean_text(data["hypothesis"], 500), engine=data["engine"],
                   metric=clean_text(data.get("metric") or "conversion", 60), min_sample=max(30, n), max_days=data.get("max_days") or 28,
                   budget=data.get("budget") or 0, opportunity_id=data.get("opportunity_id"),
                   variants=[{"name": x, "trials": 0, "successes": 0} for x in names])
    s.add(e)
    if e.opportunity_id and (o := s.get(Opportunity, e.opportunity_id)):
        o.status = "testing"
    s.flush()
    audit.record(s, "owner", "experiment.started", f"experiment:{e.id}", min_sample=e.min_sample)
    emit(s, "experiments")
    return e


def record(s: Session, e: Experiment, index: int, trials: int, successes: int) -> None:
    if e.status != "running":
        raise ValueError("this experiment has ended")
    if not 0 <= index < len(e.variants) or trials < 0 or not 0 <= successes <= trials:
        raise ValueError("successes must be between 0 and trials")
    vs = [dict(v) for v in e.variants]
    vs[index]["trials"] += trials
    vs[index]["successes"] += successes
    e.variants = vs
    evaluate(s, e)
    emit(s, "experiments")


def analyse(e: Experiment) -> dict:
    a, rest = e.variants[0], e.variants[1:]
    # Bonferroni: three challengers get three chances to look good by luck.
    alpha = 0.05 / len(rest)
    out = []
    for v in rest:
        t = two_proportion(a["successes"], a["trials"], v["successes"], v["trials"])
        out.append({"name": v["name"], **{k: round(x, 5) for k, x in t.items()}, "significant": t["p_value"] < alpha})
    ready = all(v["trials"] >= e.min_sample for v in e.variants)
    wins = sorted((c for c in out if c["significant"] and c["diff"] > 0), key=lambda c: -c["diff"])
    loses = all(c["significant"] and c["diff"] < 0 for c in out)
    winner = wins[0]["name"] if wins else a["name"] if loses else None
    return {"ready": ready, "comparisons": out, "winner": winner if ready else None, "alpha": alpha,
            "progress_pct": min(100, round(100 * min(v["trials"] for v in e.variants) / e.min_sample))}


def evaluate(s: Session, e: Experiment) -> None:
    r = analyse(e)
    expired = utcnow() - e.created_at > timedelta(days=e.max_days)
    if e.status == "running" and (r["ready"] or expired):
        e.status, e.concluded_at = "concluded", utcnow()
        verdict = "winner" if r["winner"] else "no_difference" if r["ready"] else "not_enough_data"
        r["verdict"] = verdict
        audit.record(s, "system", "experiment.concluded", f"experiment:{e.id}", verdict=verdict, winner=r["winner"])
    e.result = r


def stop(s: Session, e: Experiment) -> None:
    if e.status != "running":
        raise ValueError("this experiment has ended")
    e.result = {**analyse(e), "winner": None, "verdict": "stopped_early"}
    e.status, e.concluded_at = "stopped", utcnow()
    audit.record(s, "owner", "experiment.stopped", f"experiment:{e.id}")


@job("experiments.evaluate", "Evaluate experiments", "ประเมินการทดลอง")
def evaluate_job(ctx):
    with ctx.session() as s:
        rows = s.scalars(select(Experiment).where(Experiment.status == "running")).all()
        for e in rows:
            evaluate(s, e)
        emit(s, "experiments")
        return {"checked": len(rows), "concluded": sum(e.status == "concluded" for e in rows)}
