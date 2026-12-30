import math
import random
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from conftest import ok
from sqlalchemy import select

from revenue_os.business import accounts, finance, publishing, stats
from revenue_os.core import settings
from revenue_os.core.db import utcnow
from revenue_os.engines import decisions, experiments, planner
from revenue_os.models import Account, Approval, ContentItem, Decision, Experiment, Parameter, Publication


def seed_posts(s, a, spec, start=60):
    """spec: list of (hour, topic, views)."""
    tz = ZoneInfo("Asia/Bangkok")
    for i, (hour, topic, views) in enumerate(spec):
        when = datetime.combine(finance.today() - timedelta(days=start - i), time(hour), tz)
        c = ContentItem(topic=topic, title="t", format="list", status="ready", script=[], meta={}, brief={})
        s.add(c)
        s.flush()
        p = Publication(content_id=c.id, account_id=a.id, expected_account_ref=accounts.ref(a), scheduled_at=when, published_at=when, status="published", mode="assisted")
        s.add(p)
        s.flush()
        publishing.save_content_metric(s, p.id, when.date() + timedelta(days=7), {"views": views}, "manual")


def acct(s, pid="1111111"):
    a, _ = accounts.register(s, {"platform": "facebook", "platform_account_id": pid, "name": pid})
    a.can_publish = True
    return a


def test_statistics_match_reference_values():
    t = stats.two_proportion(50, 1000, 80, 1000)
    assert t["p_value"] == pytest.approx(0.00648, abs=1e-4)
    w = stats.welch([27.5, 21.0, 19.0, 23.6, 17.0, 17.9, 16.9, 20.1, 21.9, 22.6, 23.1, 19.6, 19.0, 21.7, 21.4],
                    [27.1, 22.0, 20.8, 23.4, 23.4, 23.5, 25.8, 22.0, 24.8, 20.2, 21.9, 22.1, 22.9, 30.5, 24.4])
    # Independent check: Welch's t computed by hand gives t=2.852, df=27.8 -> p about 0.0081
    assert w["p_value"] == pytest.approx(0.0081, abs=6e-4)
    assert stats.betainc(2, 3, 0.4) == pytest.approx(0.5248, abs=1e-4)
    assert stats.sample_size(0.05, 0.2) == pytest.approx(8155, abs=10)


def test_no_data_means_no_decision(db):
    with db.session() as s:
        acct(s)
        r = decisions.run(s)
        assert r["decisions"] == [] and {x["rule"] for x in r["skipped"]} >= {"posting_hour", "topic_weight", "allocation"}


def test_noise_does_not_trigger_changes(db):
    rnd, made = random.Random(1), 0
    with db.session() as s:
        for k in range(12):
            a = acct(s, str(2_000_000 + k))
            seed_posts(s, a, [(19 if i % 2 else 12, "x", int(rnd.lognormvariate(7, 0.5))) for i in range(24)])
        made = len(decisions.run(s)["decisions"])
    assert made <= 2


def test_better_hour_is_applied_once_logged_and_rolled_back_when_worse(db):
    rnd = random.Random(2)
    with db.session() as s:
        a = acct(s)
        seed_posts(s, a, [(19, "x", rnd.randint(90, 130)) if i % 2 else (12, "x", rnd.randint(280, 360)) for i in range(20)])
        r = decisions.run(s)
        assert len(r["decisions"]) == 1
        d = s.get(Decision, r["decisions"][0])
        assert d.status == "applied" and a.strategy["posting_hours"] == [12]
        assert d.evidence["p_value"] < 0.05 and d.why["th"] and d.rollback_when["drop_pct"] == 15
        assert decisions.run(s)["decisions"] == []
        d.review_at = utcnow() - timedelta(minutes=1)
        d.rollback_when = {**d.rollback_when, "after_days": 13}
        seed_posts(s, a, [(12, "x", 40)] * 4, start=12)
        out = decisions.review(s)
        assert out["rolled_back"] == 1 and a.strategy["posting_hours"] == [19]
        assert d.status == "rolled_back" and d.outcome["change_pct"] < -15


def test_review_waits_for_data_then_gives_up(db):
    with db.session() as s:
        a = acct(s)
        seed_posts(s, a, [(19, "x", 100) if i % 2 else (12, "x", 300 + i) for i in range(20)])
        d = s.get(Decision, decisions.run(s)["decisions"][0])
        for _ in range(3):
            d.review_at = utcnow() - timedelta(minutes=1)
            assert decisions.review(s)["waiting"] == 1
        d.review_at = utcnow() - timedelta(minutes=1)
        assert decisions.review(s)["rolled_back"] == 1


def test_autonomy_off_asks_first(db):
    from revenue_os.core import approvals
    with db.session() as s:
        settings.put(s, "engine_autonomy", False)
        a = acct(s)
        seed_posts(s, a, [(19, "x", 100) if i % 2 else (12, "x", 300 + i) for i in range(20)])
        d = s.get(Decision, decisions.run(s)["decisions"][0])
        assert d.status == "proposed" and a.strategy["posting_hours"] == [19]
        approvals.decide(s, s.scalar(select(Approval.id)), True)
        assert d.status == "applied" and a.strategy["posting_hours"] == [12]


def test_engine_cannot_leave_its_sandbox(db):
    with db.session() as s:
        a = acct(s)
        decisions.ensure_parameters(s)
        for subject, field, value in (("account:1", "auto_publish", True), ("account:1", "status", "paused"), ("parameter:min_evidence", "value", 5),
                                      ("parameter:engine_weight:social", "value", 0.1), ("setting:spend_limit_month", "value", 9)):
            with pytest.raises(PermissionError):
                decisions._write(s, subject, field, value)
        decisions._write(s, "account:1", "allocation", 99)
        assert a.allocation == 2.0


def test_allocation_follows_profit_per_hour(db):
    from revenue_os.models import TimeEntry
    with db.session() as s:
        for i, amount in enumerate((900_000, 300_000, 10_000)):
            a = acct(s, str(3_000_000 + i))
            s.add(TimeEntry(day=finance.today(), minutes=300, engine="social", account_id=a.id))
            finance.post(s, kind="revenue", amount=amount, engine="social", account_id=a.id)
        decisions.run(s)
        assert [round(a.allocation, 2) for a in s.scalars(select(Account).order_by(Account.id))] == [1.25, 1.0, 0.75]


def test_experiment_verdicts(db):
    with db.session() as s:
        mk = lambda **k: experiments.create(s, {"name": "n", "hypothesis": "h", "engine": "youtube", "variants": ["A", "B"], "min_sample": 1000, **k})  # noqa: E731
        e = mk()
        experiments.record(s, e, 0, 1000, 50)
        experiments.record(s, e, 1, 500, 60)
        assert e.status == "running" and e.result["winner"] is None  # no peeking
        experiments.record(s, e, 1, 500, 40)
        assert (e.status, e.result["winner"]) == ("concluded", "B")
        e = mk()
        experiments.record(s, e, 0, 1000, 50)
        experiments.record(s, e, 1, 1000, 52)
        assert e.result["verdict"] == "no_difference"
        with pytest.raises(ValueError):
            experiments.record(s, e, 1, 1, 0)
        with pytest.raises(Exception, match="exceed"):
            mk(budget=100)
        e = mk()
        e.created_at = utcnow() - timedelta(days=60)
        experiments.evaluate(s, e)
        assert e.result["verdict"] == "not_enough_data"
        assert mk(base_rate_pct=5, min_lift_pct=20).min_sample > 8000


def test_planner_respects_weights_and_does_not_pile_up(db):
    with db.session() as s:
        a = acct(s)
        a.strategy = {**accounts.DEFAULT_STRATEGY, "topics": ["A", "B"], "topic_weights": {"A": 2.0, "B": 0.5}, "weekly_target": 10, "posting_hours": [9, 20]}
        assert len(planner.plan_week(s)["created"]) == 10
        assert planner.plan_week(s)["created"] == []
        rows = s.scalars(select(ContentItem)).all()
        assert sum(c.topic == "A" for c in rows) == 8
        assert len({c.meta["plan"]["slot"] for c in rows}) == 10
        assert {datetime.fromisoformat(c.meta["plan"]["slot"]).hour for c in rows} == {9, 20}


def test_demo_dataset_never_touches_real_data(client, db, drain):
    r = ok(client.post("/api/demo/seed"))
    assert r["accounts"] == 5 and r["decisions"] >= 2
    ok(client.post("/api/demo/seed"))
    demo = {"x-dataset": "demo"}
    assert ok(client.get("/api/overview", headers=demo))["has_data"]
    real = ok(client.get("/api/overview"))
    assert not real["has_data"] and real["finance"]["current"]["revenue"] == 0 and real["accounts"] == 0
    with db.session() as s:
        for m in (Account, Decision, Experiment, ContentItem):
            assert s.scalar(select(m).limit(1)) is None
        assert s.scalar(select(Parameter).limit(1)) is not None
    aid = ok(client.get("/api/accounts", headers=demo))[0]["id"]
    assert client.post(f"/api/accounts/{aid}/connect", headers=demo).status_code == 409
    assert client.get(f"/api/accounts/{aid}/metrics").status_code == 404
    drain()
    ok(client.post("/api/demo/clear"))
    assert ok(client.get("/api/accounts", headers=demo)) == []


def test_log_mean_guard():
    assert math.isclose(stats.shrunk_mean([10] * 5, 0, 5), 5)
