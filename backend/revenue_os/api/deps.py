from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

COOKIE = "ros_session"


def is_demo(request: Request) -> bool:
    return request.headers.get("x-dataset") == "demo" or request.query_params.get("dataset") == "demo"


def get_session(request: Request) -> Iterator[Session]:
    readonly = request.method in ("GET", "HEAD")
    with request.app.state.db.session(demo=is_demo(request), readonly=readonly) as s:
        yield s


# scope="function": commit before the response is sent, so a client that reads right after a write sees it.
DB = Annotated[Session, Depends(get_session, scope="function")]


def found(obj, what: str = "item"):
    if obj is None:
        raise HTTPException(404, f"{what} not found")
    return obj


def real_only(request: Request) -> None:
    if is_demo(request):
        raise HTTPException(409, "switch to your real data to do this")
