import asyncio

import common
import main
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
