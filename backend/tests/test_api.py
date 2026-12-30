import pytest
from conftest import ok, wait_for
from fastapi.testclient import TestClient
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect

from revenue_os.app import create_app
from revenue_os.models import Job, Schedule

BASE = "http://127.0.0.1:8765"
H = {"x-revenue-os": "1"}


def test_every_api_route_needs_a_session(app):
    from fastapi.routing import APIRoute

    from revenue_os.api import business, system
    from revenue_os.app import PUBLIC
    n = 0
    with TestClient(app, base_url=BASE, headers=H) as c:
        for r in [*system.router.routes, *business.router.routes]:
            if isinstance(r, APIRoute) and r.path not in PUBLIC:
                path = r.path.replace("{action}", "seed")
                import re
                path = re.sub(r"\{\w+\}", "1", path)
                for m in r.methods:
                    assert c.request(m, path).status_code == 401, (m, path)
                    n += 1
    assert n > 80


def test_cross_site_requests_are_refused(client):
    assert client.get("/api/settings", headers={"host": "evil.example"}).status_code == 403
    assert client.get("/api/settings", headers={"origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/control", json={"action": "pause"}, headers={"x-revenue-os": "0"}).status_code == 403
    assert client.get("/api/settings", headers={"origin": BASE}).status_code == 200


def test_login_flow_and_throttle(client, app):
    assert client.post("/api/auth/setup", json={"password": "another password"}).status_code == 409
    ok(client.post("/api/auth/logout"))
    assert client.get("/api/jobs").status_code == 401
    for _ in range(5):
        assert client.post("/api/auth/login", json={"password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"password": "correct horse"}).status_code == 429
    app.state.throttle.ok()
    ok(client.post("/api/auth/login", json={"password": "correct horse"}))
    assert client.post("/api/auth/password", json={"current": "x", "new": "0123456789"}).status_code == 403
    ok(client.post("/api/auth/password", json={"current": "correct horse", "new": "0123456789"}))
    ok(client.get("/api/jobs"))


def test_websocket_auth_and_push(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/live", headers={"origin": "https://evil.example"}):
            pass
    url = "ws://127.0.0.1:8765/api/live"
    with client.websocket_connect(url, headers={"origin": BASE, "host": "127.0.0.1:8765"}) as ws:
        ok(client.post("/api/transactions", json={"kind": "revenue", "amount": 100}))
        assert ws.receive_json()["topic"] == "finance"


def test_read_endpoints_work_empty_and_with_demo_data(client):
    paths = ["overview", "finance", "transactions", "time", "platforms", "accounts", "growth", "content/options", "content", "assets", "publications", "leads", "services", "projects",
             "affiliate/products", "affiliate/links", "digital", "shop", "radar", "decisions", "experiments", "imports", "jobs", "jobs/kinds", "schedules", "approvals", "alerts",
             "system", "audit", "audit/verify", "backups", "settings"]
    for p in paths:
        ok(client.get(f"/api/{p}"))
    ok(client.post("/api/demo/seed"))
    for p in paths:
        ok(client.get(f"/api/{p}", headers={"x-dataset": "demo"}))
    assert client.get("/api/export/transactions?dataset=demo").text.count("\n") > 20


def test_bad_input_is_a_clear_client_error(client):
    assert client.post("/api/transactions", json={"kind": "revenue", "amount": -5}).status_code == 422
    assert client.post("/api/transactions", json={"kind": "revenue", "amount": 5, "account_id": 99}).status_code == 404
    assert client.patch("/api/settings", json={"spend_limit_month": 500}).status_code == 403
    ok(client.patch("/api/settings", json={"spend_limit_month": 500, "password": "correct horse"}))
    assert client.put("/api/settings/commands", json={"name": "x", "argv": ["no-such-program", "{output}"], "password": "correct horse"}).status_code == 422
    assert client.patch("/api/schedules/backup", json={"cron": "99 * * * *"}).status_code == 422
    assert client.get("/api/unknown").status_code == 404
    assert client.get("/..%2f..%2fconfig.py").status_code in (200, 404, 503)
    assert "REVENUE_OS" not in client.get("/..%2fconfig.py").text


def test_restart_keeps_state_and_runs_missed_schedules(cfg):
    from datetime import timedelta

    from revenue_os.core.db import utcnow
    a = create_app(cfg, start_workers=False)
    with a.state.db.session() as s:
        s.scalar(select(Schedule).where(Schedule.key == "backup")).last_fired_at = utcnow() - timedelta(days=3)
    a.state.db.dispose()
    with TestClient(create_app(cfg), base_url=BASE, headers=H) as c:
        ok(c.post("/api/auth/setup", json={"password": "correct horse"}))
        ok(c.post("/api/transactions", json={"kind": "revenue", "amount": 700}))

        def backed_up():
            return [j for j in ok(c.get("/api/jobs"))["items"] if j["kind"] == "system.backup" and j["status"] == "succeeded"]

        assert len(wait_for(backed_up)) == 1
        assert ok(c.get("/api/backups"))["items"]
        assert ok(c.get("/api/system"))["threads_alive"] == cfg.workers + 1
        assert next(x for x in ok(c.get("/api/schedules")) if x["key"] == "backup")["next_run_at"]
        assert c.post("/api/backups/restore", json={"name": "../x", "password": "correct horse"}).status_code == 404
    with TestClient(create_app(cfg), base_url=BASE, headers=H) as c:
        ok(c.post("/api/auth/login", json={"password": "correct horse"}))
        assert ok(c.get("/api/transactions"))[0]["amount"] == 700


def test_migrations_match_models(db):
    from alembic.autogenerate import compare_metadata
    from alembic.runtime.migration import MigrationContext

    from revenue_os.core.db import Base
    with db.engine.connect() as c:
        assert compare_metadata(MigrationContext.configure(c), Base.metadata) == []


def test_schema_downgrade_and_upgrade(cfg, app):
    from alembic import command

    from revenue_os.core.migrate import alembic_config, upgrade
    with app.state.db.engine.connect() as c:
        command.downgrade(alembic_config(c), "base")
        c.commit()
    assert upgrade(app.state.db)


def test_manual_job_and_retry_rules(client, db, drain):
    ok(client.post("/api/jobs/run/system.cleanup"))
    assert drain()[0].status == "succeeded"
    assert client.post("/api/jobs/run/publication.publish").status_code == 404
    with db.session() as s:
        s.add(Job(kind="publication.publish", payload={"publication_id": 1}, status="failed"))
    jid = ok(client.get("/api/jobs?status=failed"))["items"][0]["id"]
    assert client.post(f"/api/jobs/{jid}/retry").status_code == 409
