import ast
import asyncio
import pathlib
import re

import pytest
from fastapi.testclient import TestClient

import common
import main
from data import set_market_data
from data.base import FundamentalsResult, MarketDataProvider, NotSupported
from data.cache import MemoryCache
from data.service import MarketDataService
from routers import market, news
from testing_auth import iter_routes


def test_cache_has_no_seeded_data():
    assert common._CACHE == {} or all("expires_at" in v for v in common._CACHE.values())
    assert "trending_signals" not in common._CACHE
    assert "intelligence_stream" not in common._CACHE


def test_indices_unavailable_without_fallback(monkeypatch):
    common._CACHE.clear()
    monkeypatch.setattr(market, "_fetch_single_index", lambda sym: None)
    data = asyncio.run(market.get_indices_live())
    assert set(data) == {"nifty", "sensex", "banknifty"}
    for v in data.values():
        assert v["status"] == "unavailable"
        assert v["source"] and v["as_of"]
        assert "price" not in v
    assert common.get_cached("market_indices") is None


def test_news_feed_has_no_canned_fallback(monkeypatch):
    common._CACHE.clear()
    monkeypatch.setattr(news, "_fetch_single_news", lambda sym, n=6: [])

    async def no_headlines():
        return []

    monkeypatch.setattr(news, "_publisher_headlines", no_headlines)
    assert asyncio.run(news.fetch_news_feed("", None, 8)) == []


def test_unavailable_shape():
    out = common.unavailable("X", "why")
    assert out["status"] == "unavailable" and out["source"] == "X" and out["as_of"]


def test_signals_endpoint_removed():
    paths = {p for p, _ in iter_routes(main.app.routes)}
    assert "/api/patterns" in paths
    assert "/api/news/signals" not in paths


def test_calibration_metrics():
    from calibration import brier_score, reliability_bins

    assert brier_score([1.0, 0.0], [1, 0]) == 0.0
    assert brier_score([0.5, 0.5], [1, 0]) == 0.25
    bins = reliability_bins([0.1, 0.15, 0.9], [0, 0, 1], n_bins=10)
    assert sum(b[2] for b in bins) == 3


# Instructions to trade, and claims about what happens next. The product says it makes neither.
ADVICE = re.compile(
    r"\b(reduce|trim|book(ing)? (partial )?profits?|accumulate|stop[- ]loss|buy near|sell near|hedg(e|ing)|reallocate|"
    r"rebalance|actionable|bounce likely|risk elevated|moat|favou?red|recommended|suggested_sl|suggestions)\b", re.I)
RULE_FILES = ("orchestrator.py", "routers/analysis.py", "routers/market.py")


def _emitted_strings(path):
    """String literals in the module, except docstrings and lines that tell the model what not to do."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and n.body and isinstance(n.body[0], ast.Expr)}
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
            for sentence in re.split(r"(?<=[.!?])\s", n.value):
                if not re.search(r"\b(do not|never)\b", sentence, re.I):
                    yield n.lineno, sentence


@pytest.mark.parametrize("name", RULE_FILES)
def test_rule_based_text_never_tells_anyone_to_trade(name):
    path = pathlib.Path(main.__file__).parent / name
    found = [(line, s) for line, s in _emitted_strings(path) if ADVICE.search(s)]
    assert not found


def _fundamentals(**info):
    class P(MarketDataProvider):
        name = "facts"

        def configured(self):
            return True

        def quote(self, symbol):
            raise NotSupported("n/a")

        def history(self, symbol, period):
            raise NotSupported("n/a")

        def fundamentals(self, symbol):
            return FundamentalsResult({"currentPrice": 100.0, **info}, self.name, "2025-01-03T10:00:00+00:00")

    set_market_data(MarketDataService([P()], MemoryCache()))
    r = TestClient(main.app).post("/api/opportunity", json={"symbol": "INFY"})
    assert r.status_code == 200, r.text
    return r.json()


def test_missing_fundamentals_stay_missing_and_a_real_zero_stays_zero():
    f = _fundamentals(returnOnEquity=0.0)["fundamentals"]
    assert f["roe"] == "0.0%"
    assert f["revenue_growth"] is None and f["dividend_yield"] is None and f["debt_equity"] is None


def test_fundamental_signals_carry_the_title_the_screen_shows():
    d = _fundamentals(returnOnEquity=0.25, debtToEquity=200)
    assert [s["headline"] for s in d["signals"]] == ["Return on equity is 25.0%", "Debt is 200% of equity"]
    assert all(s["category"] and s["detail"] for s in d["signals"])


def test_portfolio_and_explanation_name_the_real_provider(monkeypatch):
    async def no_llm(*a, **k):
        return ""

    async def no_news(*a, **k):
        return []

    monkeypatch.setattr(common, "_groq_chat", no_llm)
    monkeypatch.setattr("orchestrator._headlines_for", no_news)
    c = TestClient(main.app)
    p = c.post("/api/portfolio", json={"holdings": [{"symbol": "INFY", "qty": 1, "avg_cost": 10}]}).json()
    assert p["source"] == "test-fixture" and p["as_of"].startswith("2025-01-03")
    x = c.get("/api/orchestrate/explain/INFY").json()
    assert "test-fixture" in x["source"] and "Yahoo" not in x["source"]
