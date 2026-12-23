"""Startup schema check. Production must already be migrated (alembic upgrade head); dev SQLite is auto-created."""
import logging
import os

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text

from db.models import NON_VECTOR_TABLES, Base
from db.session import get_engine, is_postgres

logger = logging.getLogger("investedge.db")
ALEMBIC_INI = os.path.join(os.path.dirname(os.path.dirname(__file__)), "alembic.ini")


def head_revision() -> str:
    cfg = Config(ALEMBIC_INI)
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(ALEMBIC_INI), "migrations"))
    head = ScriptDirectory.from_config(cfg).get_current_head()
    if head is None:
        raise RuntimeError("alembic has no head revision")
    return head


async def current_revision() -> str | None:
    async with get_engine().connect() as c:
        try:
            return (await c.execute(text("SELECT version_num FROM alembic_version"))).scalar_one_or_none()
        except Exception:
            return None


async def ensure_schema(production: bool) -> None:
    head = head_revision()
    if is_postgres():
        cur = await current_revision()
        if cur != head:
            msg = f"Database schema is at {cur!r}, code expects {head!r}. Run: alembic upgrade head"
            if production:
                raise RuntimeError(msg)
            logger.warning(msg)
        return
    if production:
        raise RuntimeError("Production requires Postgres")
    async with get_engine().begin() as c:
        await c.run_sync(lambda sync_conn: Base.metadata.create_all(sync_conn, tables=NON_VECTOR_TABLES))
    logger.warning("Development SQLite database ready (tables created without Alembic).")
