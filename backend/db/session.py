"""Async SQLAlchemy engine/session. Postgres in production; a local SQLite file in development only."""
import logging
import os
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Optional

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from config import get_settings, testing

logger = logging.getLogger("investedge.db")
DEV_SQLITE = "sqlite+aiosqlite:///" + os.path.join(os.path.dirname(os.path.dirname(__file__)), "investedge.db").replace("\\", "/")

_engine: Optional[AsyncEngine] = None
_sessionmaker: Optional[async_sessionmaker[AsyncSession]] = None
_url_override: Optional[str] = None


def _async_url(url: str) -> str:
    u = make_url(url)
    if u.drivername in ("postgres", "postgresql", "postgresql+psycopg2", "postgresql+psycopg"):
        u = u.set(drivername="postgresql+asyncpg")
    elif u.drivername == "sqlite":
        u = u.set(drivername="sqlite+aiosqlite")
    return u.render_as_string(hide_password=False)


def database_url() -> str:
    if _url_override:
        return _async_url(_url_override)
    url = get_settings().database_url
    if url:
        return _async_url(url)
    return DEV_SQLITE


def is_postgres() -> bool:
    return make_url(database_url()).get_backend_name() == "postgresql"


def sync_database_url() -> str:
    """psycopg URL for the few sync callers (RAG vector store, Alembic)."""
    u = make_url(database_url())
    if u.get_backend_name() == "postgresql":
        u = u.set(drivername="postgresql+psycopg")
    elif u.get_backend_name() == "sqlite":
        u = u.set(drivername="sqlite")
    return u.render_as_string(hide_password=False)


def get_engine() -> AsyncEngine:
    global _engine, _sessionmaker
    if _engine is None:
        kwargs: dict[str, Any] = {}
        if testing():
            kwargs["poolclass"] = NullPool          # TestClient spins up a fresh event loop per request
        else:
            kwargs.update(pool_size=10, max_overflow=10, pool_pre_ping=True)
        url = database_url()
        if url.startswith("sqlite"):
            kwargs = {"poolclass": NullPool}
        _engine = create_async_engine(url, **kwargs)
        _sessionmaker = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    get_engine()
    assert _sessionmaker is not None
    return _sessionmaker


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """Transactional scope: commits on success, rolls back on error."""
    async with get_sessionmaker()() as session:
        async with session.begin():
            yield session


async def dispose_engine() -> None:
    global _engine, _sessionmaker
    if _engine is not None:
        await _engine.dispose()
    _engine, _sessionmaker = None, None


def set_database_url(url: Optional[str]) -> None:
    """Test/dev hook. Call dispose_engine() first if an engine already exists."""
    global _url_override, _engine, _sessionmaker
    _url_override, _engine, _sessionmaker = url, None, None
