"""
Root conftest.py — adds backend/ to sys.path so both import styles work:
  - `from backend.main import app`  (used by backend/tests/)
  - `from backtesting.routes import ...` (used by main.py itself)
"""
import os
import sys

# Allow `from backend.X import ...` and bare `from X import ...` to coexist
backend_dir = os.path.join(os.path.dirname(__file__), "backend")
root_dir = os.path.dirname(__file__)

for p in [backend_dir, root_dir]:
    if p not in sys.path:
        sys.path.insert(0, p)


# ── Hermetic market data: no test may reach a vendor API ─────────────────────
import numpy as np
import pandas as pd
import pytest

from data import set_market_data
from data.base import EarningsDatesResult, FundamentalsResult, HistoryResult, MarketDataProvider, Quote, SymbolNotFound
from data.service import MarketDataService


class FixtureProvider(MarketDataProvider):
    """Deterministic synthetic provider so no test touches the network. Test-only; never imported by app code."""
    name = "test-fixture"
    UNKNOWN = {"NOSUCH", "NOSUCH.NS"}

    def configured(self) -> bool:
        return True

    def _frame(self, symbol: str, n: int = 800) -> pd.DataFrame:
        seed = sum(ord(c) for c in symbol) % 1000
        rng = np.random.default_rng(seed)
        close = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.012, n)))
        idx = pd.bdate_range(end="2025-01-03", periods=n, name="date")
        return pd.DataFrame({"open": close * 0.998, "high": close * 1.01, "low": close * 0.99,
                             "close": close, "volume": rng.integers(1_000_000, 2_000_000, n).astype(float)}, index=idx)

    def history(self, symbol, period):
        if symbol.upper() in self.UNKNOWN:
            raise SymbolNotFound(symbol)
        days = {"d": 1, "mo": 22, "y": 252}
        import re
        n, unit = re.match(r"(\d+)(d|mo|y)", period).groups()
        df = self._frame(symbol).tail(max(int(n) * days[unit], 5))
        return HistoryResult(df, self.name, df.index[-1].isoformat())

    def quote(self, symbol):
        h = self.history(symbol, "5d").frame
        p, prev = float(h["close"].iloc[-1]), float(h["close"].iloc[-2])
        return Quote(symbol, p, prev, round((p - prev) / prev * 100, 2), float(h["volume"].iloc[-1]),
                     self.name, "2025-01-03T10:00:00+00:00")

    def fundamentals(self, symbol):
        if symbol.upper() in self.UNKNOWN:
            raise SymbolNotFound(symbol)
        return FundamentalsResult({"currentPrice": 100.0, "trailingPE": 20.0, "sector": "Test", "shortName": symbol},
                                  self.name, "2025-01-03T10:00:00+00:00")

    def earnings_dates(self, symbol):
        return EarningsDatesResult(["2024-12-10", "2024-09-10", "2024-06-10", "2024-03-10"], self.name,
                                   "2025-01-03T10:00:00+00:00")




@pytest.fixture(autouse=True)
def _hermetic_market_data():
    set_market_data(MarketDataService([FixtureProvider()]))
    yield
    set_market_data(None)


@pytest.fixture(autouse=True)
def _hermetic_embeddings():
    """Tests never load the real ONNX model (network download). Application code has no fake fallback."""
    from rag.embeddings import set_embedding_provider
    from testing_embeddings import HashEmbeddingProvider
    set_embedding_provider(HashEmbeddingProvider(dim=384))
    yield
    set_embedding_provider(None)


@pytest.fixture(autouse=True)
def _block_network(monkeypatch):
    """Rule: tests are hermetic. Any real outbound connection fails the test."""
    import socket

    real_connect = socket.socket.connect

    def guarded(self, address):
        host = address[0] if isinstance(address, tuple) else address
        if isinstance(host, str) and host not in ("127.0.0.1", "localhost", "::1") and not host.startswith("/"):
            raise RuntimeError(f"Network access blocked in tests: {address!r}")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)

    # asyncio on Windows connects through the proactor, not socket.connect, so also refuse name lookups.
    real_getaddrinfo = socket.getaddrinfo

    def guarded_lookup(host, *args, **kwargs):
        name = host.decode() if isinstance(host, bytes) else host
        if name not in (None, "127.0.0.1", "localhost", "::1", "testserver"):
            raise RuntimeError(f"Network access blocked in tests: {name!r}")
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", guarded_lookup)


# ── Auth: tests sign their own Supabase-style JWTs with a throwaway RSA key ──
from cryptography.fernet import Fernet

import auth as _auth
import broker_tokens as _broker
import llm_budget as _budget
from config import reset_settings_cache
from testing_auth import _RSA, TEST_SUPABASE_URL, make_token


@pytest.fixture(name="make_token")
def _make_token_fixture():
    return make_token


@pytest.fixture(autouse=True)
def _auth_setup(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", TEST_SUPABASE_URL)
    monkeypatch.setenv("BROKER_TOKEN_KEY", Fernet.generate_key().decode())
    monkeypatch.delenv("SUPABASE_JWT_SECRET", raising=False)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)
    monkeypatch.setenv("DAILY_LLM_TOKEN_BUDGET", "50000")
    reset_settings_cache()
    _auth.set_key_resolver(lambda token, alg: _RSA.public_key())
    _budget.set_budget(None)
    _broker.set_broker_service(None)
    yield
    _auth.set_key_resolver(None)
    _budget.set_budget(None)
    _broker.set_broker_service(None)
    reset_settings_cache()


# Every TestClient carries a default regular-user token. Send {"Authorization": ""} to go anonymous.
from starlette.testclient import TestClient as _TC

_orig_init = _TC.__init__


def _init(self, *a, **kw):
    _orig_init(self, *a, **kw)
    self.headers.setdefault("Authorization", f"Bearer {make_token(exp_in=6 * 3600)}")


_TC.__init__ = _init


# ── Database: real Postgres 16 + pgvector (embedded via pgserver, or TEST_DATABASE_URL), migrated with Alembic ──
import subprocess
import sys
import tempfile

import db.session as _dbsession


@pytest.fixture(scope="session")
def pg_url():
    import os as _os
    url = _os.environ.get("TEST_DATABASE_URL")
    server = None
    if not url:
        import pgserver
        server = pgserver.get_server(tempfile.mkdtemp(prefix="investedge_pg_"), cleanup_mode="stop")
        url = server.get_uri().replace("postgresql://", "postgresql+psycopg://", 1)
    r = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=_os.path.join(root_dir, "backend"),
                       env={**_os.environ, "DATABASE_URL": url}, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    yield url
    if server is not None:
        try:
            server.cleanup()
        except Exception:
            pass


TRUNCATE = "TRUNCATE signals, signal_outcomes, conversations, messages, llm_metrics, rag_chunks, saved_holdings, portfolio_visits, saved_funds, ipo_filings RESTART IDENTITY CASCADE"


@pytest.fixture(autouse=True)
def _database(pg_url, monkeypatch):
    from sqlalchemy import create_engine, text

    monkeypatch.setenv("DATABASE_URL", pg_url)
    reset_settings_cache()
    _dbsession.set_database_url(None)
    eng = create_engine(_dbsession.sync_database_url())
    with eng.begin() as c:
        c.execute(text(TRUNCATE))
    eng.dispose()
    yield
    _dbsession._engine, _dbsession._sessionmaker = None, None   # NullPool in tests: nothing left open
