import os
import tempfile
import time

os.environ["REVENUE_OS_DATA_DIR"] = tempfile.mkdtemp(prefix="ros-test-")
os.environ["REVENUE_OS_SECRET_BACKEND"] = "file"

import pytest
from fastapi.testclient import TestClient

from revenue_os.app import create_app
from revenue_os.config import config as global_config
from revenue_os.models import Job


@pytest.fixture
def cfg(tmp_path):
    global_config.data_dir = tmp_path / "data"
    global_config.secret_backend = "file"
    global_config.ram_limit_pct = global_config.cpu_limit_pct = 101
    global_config.ensure_dirs()
    return global_config


@pytest.fixture
def app(cfg):
    a = create_app(cfg, start_workers=False)
    yield a
    a.state.runtime.shutdown.set()
    a.state.db.dispose()


@pytest.fixture
def db(app):
    return app.state.db


@pytest.fixture
def client(app):
    with TestClient(app, base_url="http://127.0.0.1:8765", headers={"x-revenue-os": "1"}) as c:
        assert c.post("/api/auth/setup", json={"password": "correct horse"}).status_code == 200
        yield c


@pytest.fixture
def drain(app):
    """Runs every due job in this thread, exactly as a worker would."""

    def go(limit=50):
        rt, seen = app.state.runtime, []
        for _ in range(limit):
            with rt.db.session() as s:
                j = __import__("revenue_os.core.queue", fromlist=["claim"]).claim(s, "test", ["light", "cpu", "gpu"])
            if j is None:
                return seen
            rt._execute(j, "test")
            with rt.db.session(readonly=True) as s:
                seen.append(s.get(Job, j.id))
        raise AssertionError("queue did not drain")

    return go


def wait_for(fn, timeout=20):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if v := fn():
            return v
        time.sleep(0.1)
    raise AssertionError("timed out")


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()
