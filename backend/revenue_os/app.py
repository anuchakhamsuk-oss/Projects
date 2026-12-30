"""FastAPI application: loopback API, live updates, and the built dashboard."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.exc import IntegrityError

from . import __version__
from .api import assistant, business, system
from .api.deps import COOKIE
from .config import Config
from .core import auth, events, maintenance
from .core.budget import BudgetExceeded
from .core.db import Database
from .core.jobs_registry import install_defaults
from .core.migrate import upgrade
from .core.queue import PermanentError
from .core.secrets import open_store
from .core.worker import Runtime

logger = logging.getLogger("revenue_os")
WEB = Path(__file__).resolve().parent / "web"
PUBLIC = {"/api/health", "/api/auth/state", "/api/auth/setup", "/api/auth/login", "/api/oauth/callback"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self' data:; "
       "connect-src 'self' ws://127.0.0.1:* ws://localhost:*; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")


def create_app(config: Config, *, start_workers: bool = True) -> FastAPI:
    config.ensure_dirs()
    maintenance.apply_pending_restore(config)
    db = Database(config.db_path)
    upgrade(db, before=lambda: maintenance.make_backup(config, "before-upgrade"))
    with db.session() as s:
        install_defaults(s)
    with db.session(demo=True) as s:
        from .engines.decisions import ensure_parameters

        ensure_parameters(s)
    secrets = open_store(config.data_dir, config.secret_backend)
    runtime = Runtime(config, db, secrets)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.loop = asyncio.get_running_loop()
        if start_workers:
            await asyncio.to_thread(runtime.start)
        yield
        await asyncio.to_thread(runtime.stop)
        db.dispose()

    app = FastAPI(title="Revenue OS", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.config, app.state.db, app.state.secrets, app.state.runtime = config, db, secrets, runtime
    app.state.throttle = auth.LoginThrottle()

    hosts = {f"127.0.0.1:{config.port}", f"localhost:{config.port}"}
    origins = {f"http://{h}" for h in hosts} | ({config.dev_origin} if config.dev_origin else set())

    def same_origin(headers) -> bool:
        origin = headers.get("origin")
        return headers.get("host") in hosts and (origin is None or origin in origins)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # Any website can send requests to a local port. Host stops DNS rebinding; Origin and the custom
        # header stop cross-site requests; the session cookie identifies the owner.
        path = request.url.path
        if not same_origin(request.headers):
            return JSONResponse({"detail": "request refused"}, 403)
        if path.startswith("/api/"):
            if request.method not in ("GET", "HEAD") and request.headers.get("x-revenue-os") != "1":
                return JSONResponse({"detail": "request refused"}, 403)
            if path not in PUBLIC and not path.startswith(assistant.PREFIX):  # that route checks its own token
                def signed_in() -> bool:
                    with db.session(readonly=True) as s:
                        return auth.valid_session(s, request.cookies.get(COOKIE))

                if not await asyncio.to_thread(signed_in):
                    return JSONResponse({"detail": "sign in first"}, 401)
        response = await call_next(request)
        response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if path.startswith("/api/") and not path.endswith("/file"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def problem(code: int):
        async def handler(_request: Request, exc: Exception):
            return JSONResponse({"detail": str(exc)}, code)

        return handler

    app.add_exception_handler(ValueError, problem(422))
    app.add_exception_handler(LookupError, problem(404))
    app.add_exception_handler(PermissionError, problem(403))
    app.add_exception_handler(PermanentError, problem(409))
    app.add_exception_handler(BudgetExceeded, problem(402))

    @app.exception_handler(IntegrityError)
    async def conflict(_request: Request, exc: IntegrityError):
        logger.warning("integrity error: %s", exc.orig)
        return JSONResponse({"detail": "this conflicts with an existing record"}, 409)

    app.include_router(system.public)
    app.include_router(business.oauth_public)
    app.include_router(system.router)
    app.include_router(business.router)
    app.include_router(assistant.router)

    @app.websocket("/api/live")
    async def live(ws: WebSocket):
        def signed_in() -> bool:
            with db.session(readonly=True) as s:
                return auth.valid_session(s, ws.cookies.get(COOKIE))

        if not same_origin(ws.headers) or ws.headers.get("origin") is None or not await asyncio.to_thread(signed_in):
            await ws.close(4401)
            return
        await ws.accept()
        q: asyncio.Queue[dict] = asyncio.Queue(200)
        loop = asyncio.get_running_loop()

        def offer(e: dict) -> None:
            if q.full():  # a slow client only needs to know that something changed
                q.get_nowait()
            q.put_nowait(e)

        def push(e: dict) -> None:
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(offer, e)

        off = events.subscribe(push)

        async def sender():
            while True:
                try:
                    await ws.send_json(await asyncio.wait_for(q.get(), 25))
                except TimeoutError:
                    await ws.send_json({"topic": "ping"})

        async def receiver():
            while True:
                await ws.receive_text()

        tasks = [asyncio.create_task(sender()), asyncio.create_task(receiver())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                with contextlib.suppress(WebSocketDisconnect, RuntimeError):
                    t.result()
        finally:
            off()
            for t in tasks:
                t.cancel()

    @app.get("/{path:path}")
    def web(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "not found")
        f = (WEB / path).resolve()
        if path and f.is_relative_to(WEB) and f.is_file():
            return FileResponse(f, headers={"Cache-Control": "public, max-age=31536000, immutable"} if path.startswith("assets/") else None)
        if (WEB / "index.html").exists():
            return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})
        return JSONResponse({"detail": "the dashboard has not been built (npm run build in frontend/)"}, 503)

    return app
