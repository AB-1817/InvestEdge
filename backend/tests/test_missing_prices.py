"""A blank or missing price must never turn into a value of zero."""
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import common
from data import set_market_data
from data.base import FundamentalsResult, HistoryResult, MarketDataProvider, NotSupported
from data.cache import MemoryCache
from data.service import MarketDataService
from main import app


class BlankCloses(MarketDataProvider):
    """INFY's latest close is blank (what Yahoo sends before the close is known); TCS has no closes at all."""
    name = "blank-closes"

    def configured(self):
        return True

    def quote(self, symbol):
        raise NotSupported("n/a")

    def fundamentals(self, symbol):
        return FundamentalsResult({"sector": "Technology"}, self.name, "2025-01-03T10:00:00+00:00")

    def history(self, symbol, period):
        n = 70
        close = np.linspace(100, 120, n)
        df = pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close,
                           "volume": [1e6] * n}, index=pd.bdate_range(end="2025-01-03", periods=n, name="date"))
        base = symbol.upper().replace(".NS", "")
        if base == "INFY":
            df.iloc[-1, df.columns.get_loc("close")] = np.nan
        elif base == "TCS":
            df["close"] = np.nan
        return HistoryResult(df, self.name, df.index[-1].isoformat())


@pytest.fixture
def blank_prices():
    set_market_data(MarketDataService([BlankCloses()], MemoryCache()))


def test_service_drops_a_blank_latest_close_and_dates_the_last_real_one(blank_prices):
    svc = MarketDataService([BlankCloses()], MemoryCache())
    r = svc.history("INFY.NS", "3mo")
    assert not r.frame["close"].isna().any()
    assert len(r.frame) == 69
    assert r.as_of == r.frame.index[-1].isoformat()


def test_portfolio_leaves_unpriced_holdings_out_of_totals(blank_prices):
    body = {"holdings": [{"symbol": "INFY", "qty": 10, "avg_cost": 100}, {"symbol": "TCS", "qty": 5, "avg_cost": 1000}]}
    r = TestClient(app).post("/api/portfolio", json=body).json()
    infy, tcs = r["holdings"]
    assert infy["current_price"] is not None and infy["pnl"] is not None
    assert tcs["current_price"] is None and tcs["pnl"] is None and tcs["pnl_pct"] is None
    s = r["summary"]
    assert s["unpriced"] == ["TCS"] and s["priced_count"] == 1 and s["count"] == 2
    assert s["total_invested"] == 1000.0                      # TCS's ₹5,000 is not compared with a missing value
    assert s["total_current"] == infy["current_value"]


@pytest.mark.asyncio
async def test_doctor_never_values_an_unpriced_holding_at_zero(blank_prices, monkeypatch):
    from orchestrator import get_contextual_advice
    from routers.analysis import Holding

    async def no_llm(*a, **k):
        return ""

    async def no_news(*a, **k):
        return []

    monkeypatch.setattr(common, "_groq_chat", no_llm)
    monkeypatch.setattr("orchestrator._headlines_for", no_news)
    out = await get_contextual_advice([Holding(symbol="INFY", qty=10, avg_cost=100), Holding(symbol="TCS", qty=5, avg_cost=1000)])
    assert out["unpriced"] == ["TCS"]
    assert not any("drawdown" in i.lower() for i in out["issues"])          # a missing price is not a 100% loss
    assert any("No price available for TCS" in i for i in out["issues"])
    assert all(v > 0 for v in out["sector_allocation"].values())


class EmptyProfile(BlankCloses):
    def fundamentals(self, symbol):
        return FundamentalsResult({"trailingPegRatio": None}, self.name, "2025-01-03T10:00:00+00:00")


def test_an_empty_company_profile_is_unavailable_not_a_neutral_result():
    set_market_data(MarketDataService([EmptyProfile()], MemoryCache()))
    r = TestClient(app).post("/api/opportunity", json={"symbol": "INFY"})
    assert r.status_code == 503
    d = r.json()["detail"]
    assert d["status"] == "unavailable" and d["source"] and d["as_of"] and "empty profile" in d["reason"]
