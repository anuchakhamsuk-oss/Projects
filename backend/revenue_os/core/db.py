"""Database engine, sessions, and real/demo dataset isolation.

Two rules live here so that no caller can forget them:

* Every business row is either real or demo. A session belongs to exactly one dataset; SELECT, UPDATE
  and DELETE are filtered and INSERTs are stamped automatically.
* Write transactions start with BEGIN IMMEDIATE, so concurrent workers queue on SQLite's write lock
  instead of failing half way through with SQLITE_BUSY.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import DateTime, Engine, TypeDecorator, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, with_loader_criteria


def utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator):
    """Stores UTC, always returns timezone-aware datetimes (SQLite drops tzinfo on its own)."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime passed to the database; use timezone-aware values")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return None if value is None else value.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: UTCDateTime}


class DemoScoped:
    """Mixin for business rows that exist in either the real or the demo dataset."""

    is_demo: Mapped[bool] = mapped_column(default=False, index=True)


class Database:
    def __init__(self, path: Path):
        self.path = path
        self.engine: Engine = create_engine(
            f"sqlite:///{path}", connect_args={"timeout": 15, "check_same_thread": False}, pool_size=12, max_overflow=8
        )

        @event.listens_for(self.engine, "connect")
        def _connect(dbapi_conn, _rec):
            dbapi_conn.isolation_level = None  # we emit BEGIN ourselves
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA synchronous=NORMAL")
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA busy_timeout=15000")
            cur.close()

        @event.listens_for(self.engine, "begin")
        def _begin(conn):
            conn.exec_driver_sql(f"BEGIN {conn.get_execution_options().get('sqlite_begin', 'IMMEDIATE')}")

        self.read_engine = self.engine.execution_options(sqlite_begin="DEFERRED")

    @contextmanager
    def session(self, demo: bool = False, readonly: bool = False) -> Iterator[Session]:
        s = Session(self.read_engine if readonly else self.engine, expire_on_commit=False)
        s.info["demo"] = demo
        try:
            yield s
            if readonly:
                s.expunge_all()  # rollback expires attached rows; callers keep using what they read
                s.rollback()
            else:
                s.commit()
        except BaseException:
            s.rollback()
            raise
        finally:
            s.close()

    def dispose(self) -> None:
        self.engine.dispose()


@event.listens_for(Session, "do_orm_execute")
def _scope_reads(state) -> None:
    if state.session.info.get("demo") is None or state.is_column_load or state.is_relationship_load:
        return
    if state.is_select or state.is_update or state.is_delete:
        demo = state.session.info["demo"]
        state.statement = state.statement.options(
            with_loader_criteria(DemoScoped, lambda cls: cls.is_demo == demo, include_aliases=True)
        )


@event.listens_for(Session, "before_flush")
def _stamp_writes(session: Session, _ctx, _instances) -> None:
    demo = session.info.get("demo")
    if demo is None:
        return
    for obj in session.new:
        if isinstance(obj, DemoScoped):
            obj.is_demo = demo
    for obj in session.dirty:
        if isinstance(obj, DemoScoped) and obj.is_demo != demo:
            raise RuntimeError("refusing to modify a row from the other dataset")


def to_dict(obj, *exclude: str) -> dict:
    out = {}
    for col in obj.__table__.columns:
        if col.key in exclude:
            continue
        v = getattr(obj, col.key)
        out[col.key] = v.isoformat() if hasattr(v, "isoformat") else v
    return out
