import asyncio

import main


def test_cache_has_no_seeded_data():
    assert main._CACHE == {} or all("expires_at" in v for v in main._CACHE.values())
    assert "trending_signals" not in main._CACHE
    assert "intelligence_stream" not in main._CACHE


def test_indices_unavailable_without_fallback(monkeypatch):
    main._CACHE.clear()
    monkeypatch.setattr(main, "_fetch_single_index", lambda sym: None)
    data = asyncio.run(main.get_indices_live())
    assert set(data) == {"nifty", "sensex", "banknifty"}
    for v in data.values():
        assert v["status"] == "unavailable"
        assert v["source"] and v["as_of"]
        assert "price" not in v
    assert main.get_cached("market_indices") is None


def test_news_feed_has_no_canned_fallback(monkeypatch):
    main._CACHE.clear()
    monkeypatch.setattr(main, "_fetch_single_news", lambda sym, n=6: [])
    assert asyncio.run(main.fetch_news_feed("", None, 8)) == []


def test_unavailable_shape():
    out = main.unavailable("X", "why")
    assert out["status"] == "unavailable" and out["source"] == "X" and out["as_of"]


def test_signals_endpoint_removed():
    paths = {r.path for r in main.app.routes}
    assert "/api/news/signals" not in paths


def test_calibration_metrics():
    from calibration import brier_score, reliability_bins

    assert brier_score([1.0, 0.0], [1, 0]) == 0.0
    assert brier_score([0.5, 0.5], [1, 0]) == 0.25
    bins = reliability_bins([0.1, 0.15, 0.9], [0, 0, 1], n_bins=10)
    assert sum(b[2] for b in bins) == 3
