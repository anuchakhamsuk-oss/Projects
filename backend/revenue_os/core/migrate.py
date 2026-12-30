from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from .db import Database


def alembic_config(connection=None) -> AlembicConfig:
    c = AlembicConfig()
    c.set_main_option("script_location", str(Path(__file__).resolve().parent.parent / "migrations"))
    c.set_main_option("path_separator", "os")
    c.attributes["connection"] = connection
    return c


def upgrade(db: Database, before=None) -> bool:
    """Brings the schema up to date. `before` runs first when an existing database is about to change."""
    with db.engine.connect() as conn:
        current = MigrationContext.configure(conn).get_current_revision()
        conn.rollback()
    head = ScriptDirectory.from_config(alembic_config()).get_current_head()
    if current == head:
        return False
    if current and before:
        before()
    with db.engine.connect() as conn:
        command.upgrade(alembic_config(conn), "head")
        conn.commit()
    return True
