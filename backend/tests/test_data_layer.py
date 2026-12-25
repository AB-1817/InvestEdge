"""Hermetic tests for the market-data layer: adapters (mock transport), failover, breaker, cache."""
import gzip
import json
import pathlib

import httpx
import pytest
from fastapi.testclient import TestClient

import symbols
from data import build_service, set_market_data
from data.base import DataUnavailable, HistoryResult, MarketDataProvider, NotSupported, ProviderError, SymbolNotFound
from data.breaker import CircuitBreaker
from data.cache import MemoryCache, RedisCache
from data.instruments import InstrumentMaster
from data.providers_angel import AngelProvider, _Throttle, daily_windows, parse_scrip_master
from data.providers_upstox import UpstoxProvider
from data.service import MarketDataService
from main import app

FIX = json.loads((pathlib.Path(__file__).parent / "fixtures" / "market_data.json").read_text(encoding="utf-8"))
client = TestClient(app)


def _mock(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def master(monkeypatch):
    monkeypatch.setattr(symbols, "_master", None)
    m = InstrumentMaster()
    m.load_rows(FIX["upstox_instruments"])
    yield m
    monkeypatch.setattr(symbols, "_master", None)


# ── Instrument master ────────────────────────────────────────────────────────

def test_master_keeps_only_nse_equities(master):
    assert len(master) == 2
    assert master.upstox_key("RELIANCE.NS") == "NSE_EQ|INE002A01018"
    assert master.upstox_key("^NSEI") == "NSE_INDEX|Nifty 50"
    assert master.upstox_key("JUNKBE") is None
    assert symbols.master_loaded()
    with pytest.raises(ValueError):
        symbols.normalize_symbol("NOTREAL")


def test_master_refresh_downloads_and_parses_gzip():
    body = gzip.compress(json.dumps(FIX["upstox_instruments"]).encode())
    m = InstrumentMaster()
    c = _mock(lambda req: httpx.Response(200, content=body))
    try:
        assert m.refresh(client=c) == 2
    finally:
        symbols._master = None


def test_empty_master_is_an_error():
    with pytest.raises(ValueError):
        InstrumentMaster().load_rows([{"segment": "NSE_FO", "instrument_type": "FUT"}])


# ── Upstox adapter ───────────────────────────────────────────────────────────

def test_upstox_quote_and_history(master):
    seen = []

    def handler(req: httpx.Request):
        seen.append(req)
        assert req.headers["authorization"] == "Bearer tok"
        if "/market-quote/quotes" in req.url.path:
            return httpx.Response(200, json=FIX["upstox_quote"])
        return httpx.Response(200, json=FIX["upstox_candles"])

    p = UpstoxProvider("tok", client=_mock(handler), instruments=master)
    q = p.quote("RELIANCE.NS")
    assert q.price == 2510.5 and q.prev_close == 2480.0 and q.change_pct == 1.23 and q.source == "upstox"
    h = p.history("RELIANCE", "3mo")
    assert list(h.frame.columns) == ["open", "high", "low", "close", "volume"]
    assert h.frame.index.is_monotonic_increasing and len(h.frame) == 3
    assert h.as_of.startswith("2025-01-03")
    assert "/historical-candle/NSE_EQ%7CINE002A01018/day/" in str(seen[-1].url)


def test_upstox_errors_map_correctly(master):
    def status(code):
        return UpstoxProvider("tok", client=_mock(lambda r: httpx.Response(code, json={})), instruments=master)

    with pytest.raises(ProviderError, match="token"):
        status(401).quote("TCS")
    with pytest.raises(ProviderError):
        status(503).quote("TCS")
    with pytest.raises(SymbolNotFound):
        status(200).quote("NOTLISTED")           # not in master
    with pytest.raises(SymbolNotFound):
        status(400).history("TCS", "1mo")


def test_upstox_without_token_is_not_configured(master):
    p = UpstoxProvider(None, instruments=master)
    assert not p.configured()


# ── Angel adapter ────────────────────────────────────────────────────────────

def test_angel_login_history_and_quote():
    calls = []

    def handler(req: httpx.Request):
        calls.append(req.url.path)
        if req.url.path.endswith("loginByPassword"):
            return httpx.Response(200, json=FIX["angel_login"])
        if req.url.path.endswith("getCandleData"):
            assert req.headers["authorization"] == "Bearer jwt-fixture"
            assert json.loads(req.content)["symboltoken"] == "2885"
            return httpx.Response(200, json=FIX["angel_candles"])
        if "/market/v1/quote" in req.url.path:
            return httpx.Response(200, json=FIX["angel_quote"])
        if "OpenAPIScripMaster" in str(req.url):
            return httpx.Response(200, json=FIX["angel_scrip_master"])
        return httpx.Response(404)

    p = AngelProvider("key", "C123", "1234", "JBSWY3DPEHPK3PXP", client=_mock(handler), sleep=lambda _: None)
    h = p.history("RELIANCE.NS", "6mo")
    assert len(h.frame) == 3 and h.source == "angel"
    q = p.quote("RELIANCE")
    assert q.price == 2511.0
    assert calls.count("/rest/auth/angelbroking/user/v1/loginByPassword") == 1  # session reused
    with pytest.raises(SymbolNotFound):
        p.history("NOSUCHCO", "1mo")


def test_angel_rejected_login_is_provider_error():
    def handler(r):
        if "OpenAPIScripMaster" in str(r.url):
            return httpx.Response(200, json=FIX["angel_scrip_master"])
        return httpx.Response(200, json={"status": False, "message": "bad totp"})

    c = _mock(handler)
    p = AngelProvider("key", "C123", "1234", "JBSWY3DPEHPK3PXP", client=c, sleep=lambda _: None)
    with pytest.raises(ProviderError, match="login"):
        p.history("RELIANCE", "1mo")


def _angel(handler):
    return AngelProvider("key", "C123", "1234", "JBSWY3DPEHPK3PXP", client=_mock(handler), sleep=lambda _: None)


def _angel_routes(candles, logins):
    def handler(req: httpx.Request):
        if req.url.path.endswith("loginByPassword"):
            logins.append(1)
            return httpx.Response(200, json=FIX["angel_login"])
        if "OpenAPIScripMaster" in str(req.url):
            return httpx.Response(200, json=FIX["angel_scrip_master"])
        if req.url.path.endswith("getCandleData"):
            return candles(req)
        return httpx.Response(404)
    return handler


def test_angel_logs_in_again_once_when_its_token_expires():
    logins, answers = [], [httpx.Response(200, json={"status": False, "errorcode": "AG8001", "message": "Invalid Token"}),
                           httpx.Response(200, json=FIX["angel_candles"])]
    p = _angel(_angel_routes(lambda req: answers.pop(0), logins))
    assert len(p.history("RELIANCE", "1mo").frame) == 3
    assert len(logins) == 2


def test_angel_rate_limit_does_not_throw_away_the_session():
    logins = []
    p = _angel(_angel_routes(lambda req: httpx.Response(403, text="Access denied because of exceeding access rate"), logins))
    with pytest.raises(ProviderError, match="rate limit"):
        p.history("RELIANCE", "1mo")
    with pytest.raises(ProviderError, match="rate limit"):
        p.history("RELIANCE", "1mo")
    assert len(logins) == 1


def test_angel_long_history_is_fetched_in_windows_angel_accepts():
    windows = []

    def candles(req):
        body = json.loads(req.content)
        windows.append((body["fromdate"], body["todate"]))
        return httpx.Response(200, json=FIX["angel_candles"])

    p = _angel(_angel_routes(candles, []))
    assert len(p.history("RELIANCE", "10y").frame) == 3  # duplicate days collapse
    assert len(windows) == 2
    from datetime import datetime
    for a, b in windows:
        span = datetime.strptime(b[:10], "%Y-%m-%d") - datetime.strptime(a[:10], "%Y-%m-%d")
        assert span.days < 2000


def test_daily_windows_cover_the_range_without_gaps():
    from datetime import datetime, timedelta
    end = datetime(2026, 1, 1)
    w = daily_windows(end, 5000)
    assert w[0][0] == end - timedelta(days=5000) and w[-1][1] == end
    from itertools import pairwise
    for (_, stop), (start, _) in pairwise(w):
        assert start == stop + timedelta(days=1)


def test_scrip_master_keeps_only_nse_equities():
    text = json.dumps([
        {"token": "2885", "symbol": "RELIANCE-EQ", "name": "RELIANCE", "exch_seg": "NSE"},
        {"exch_seg": "BSE", "symbol": "RELIANCE-EQ", "token": "500325"},
        {"token": "999", "symbol": "RELIANCE24DECFUT", "exch_seg": "NFO"},
        {"token": "1", "symbol": "M&M-EQ", "exch_seg": "NSE", "name": "M&M {old}"},
    ], indent=1)
    assert parse_scrip_master(text) == {"RELIANCE": "2885"}  # malformed row skipped, not fatal


def test_throttle_spaces_calls():
    t, slept = [0.0], []

    def sleep(d):
        slept.append(round(d, 2))
        t[0] += d

    th = _Throttle(0.34, clock=lambda: t[0], sleep=sleep)
    for _ in range(3):
        th.wait()
    assert slept == [0.34, 0.34]


# ── Circuit breaker ──────────────────────────────────────────────────────────

def test_breaker_opens_then_half_opens_then_closes():
    t = [0.0]
    b = CircuitBreaker(failure_threshold=2, reset_timeout=30, clock=lambda: t[0])
    b.record_failure()
    assert b.allow()
    b.record_failure()
    assert b.state == "open" and not b.allow()
    t[0] = 31
    assert b.state == "half_open" and b.allow()
    b.record_failure()                        # failed probe re-opens immediately
    assert b.state == "open"
    t[0] = 70
    b.record_success()
    assert b.state == "closed"


# ── Failover service ─────────────────────────────────────────────────────────

class Scripted(MarketDataProvider):
    def __init__(self, name, behaviour, configured=True):
        self.name, self.behaviour, self._cfg, self.calls = name, behaviour, configured, 0

    def configured(self):
        return self._cfg

    def quote(self, symbol):
        raise NotSupported("n/a")

    def history(self, symbol, period):
        self.calls += 1
        if isinstance(self.behaviour, Exception):
            raise self.behaviour
        import pandas as pd
        n = 120
        df = pd.DataFrame({c: [1.0] * n for c in ("open", "high", "low", "close", "volume")},
                          index=pd.bdate_range(end="2025-01-03", periods=n))
        return HistoryResult(df, self.name, "2025-01-03T00:00:00")


def test_failover_to_second_provider_and_breaker_skips_dead_one():
    a = Scripted("a", ProviderError("down"))
    b = Scripted("b", None)
    svc = MarketDataService([a, b], MemoryCache(), breaker_factory=lambda: CircuitBreaker(2, 60))
    for sym in ("AAA", "BBB", "CCC", "DDD"):          # distinct symbols defeat the cache
        assert svc.history(sym, "1mo").source == "b"
    assert a.calls == 2                               # breaker opened after 2 failures
    assert svc.status()[0]["circuit"] == "open"


def test_all_providers_failing_raises_unavailable_with_attempts():
    svc = MarketDataService([Scripted("a", ProviderError("x")), Scripted("b", ProviderError("y"))], MemoryCache())
    with pytest.raises(DataUnavailable) as e:
        svc.history("AAA", "1mo")
    p = e.value.to_payload()
    assert p["status"] == "unavailable" and p["as_of"] and p["source"]
    assert [a["provider"] for a in p["attempts"]] == ["a", "b"]


def test_not_found_everywhere_is_404_not_503():
    svc = MarketDataService([Scripted("a", SymbolNotFound("a")), Scripted("b", SymbolNotFound("b"))], MemoryCache())
    with pytest.raises(SymbolNotFound):
        svc.history("ZZZ", "1mo")
    assert svc.status()[0]["circuit"] == "closed"     # an answer is not a failure


def test_nothing_configured_says_so():
    svc = MarketDataService([Scripted("a", None, configured=False)], MemoryCache())
    with pytest.raises(DataUnavailable, match="no market-data provider is configured"):
        svc.history("AAA", "1mo")


def test_cache_serves_second_call_and_keeps_provenance():
    a = Scripted("a", None)
    svc = MarketDataService([a], MemoryCache())
    first = svc.history("AAA", "1mo")
    second = svc.history("AAA", "1mo")
    assert a.calls == 1
    assert (second.source, second.as_of) == (first.source, first.as_of)
    assert len(second.frame) == 120 and float(second.frame["close"].iloc[0]) == 1.0


def test_redis_cache_roundtrip_with_fake_client():
    class FakeRedis:
        def __init__(self):
            self.d = {}

        def get(self, k):
            return self.d.get(k)

        def set(self, k, v, ex=None):
            self.d[k] = v.encode()

    svc = MarketDataService([Scripted("a", None)], RedisCache(FakeRedis()))
    svc.history("AAA", "1mo")
    svc.providers[0].behaviour = ProviderError("now down")
    assert svc.history("AAA", "1mo").source == "a"    # served from Redis while upstream is down


def test_production_never_builds_yfinance(monkeypatch):
    from config import reset_settings_cache
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("ALLOW_YFINANCE", "true")
    reset_settings_cache()
    try:
        assert not any(p.dev_only for p in build_service().providers)
    finally:
        monkeypatch.delenv("ENVIRONMENT")
        reset_settings_cache()


# ── API behaviour when data is missing ───────────────────────────────────────

def _dead_service():
    return MarketDataService([Scripted("a", ProviderError("down"))], MemoryCache())


def test_patterns_returns_unavailable_payload_when_providers_fail():
    set_market_data(_dead_service())
    r = client.post("/api/patterns", json={"symbol": "RELIANCE", "period": "3mo"})
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "unavailable" and body["as_of"] and body["source"]


def test_patterns_response_carries_source_and_as_of():
    r = client.post("/api/patterns", json={"symbol": "RELIANCE", "period": "6mo"})
    assert r.status_code == 200
    assert r.json()["source"] == "test-fixture" and r.json()["as_of"].startswith("2025-01-03")


def test_patterns_returns_what_the_chart_page_draws():
    d = client.post("/api/patterns", json={"symbol": "RELIANCE", "period": "3mo"}).json()
    assert d["display"] == "RELIANCE"
    candles = d["chart_data"]
    assert 55 <= len(candles) <= 63  # the selected period, not the two years used for indicators
    c = candles[-1]
    assert all(c[k] is not None for k in ("time", "open", "high", "low", "close"))
    assert c["low"] <= min(c["open"], c["close"]) and c["high"] >= max(c["open"], c["close"])
    p = d["price"]
    assert p["open"] and p["high"] and p["low"] and p["change_pct"] is not None
    assert p["ema200"] is not None and p["52w_high"] >= p["52w_low"]
    assert set(d["bias_counts"]) == {"bullish", "bearish"}
    for sig in d["signals"]:
        assert sig["direction"] in ("bullish", "bearish", "neutral") and sig["detail"]


def test_unknown_symbol_is_404():
    r = client.post("/api/patterns", json={"symbol": "NOSUCH", "period": "3mo"})
    assert r.status_code == 404


def test_indices_unavailable_without_provider_data():
    from common import _CACHE
    _CACHE.clear()
    set_market_data(_dead_service())
    d = client.get("/api/market/indices").json()
    assert all(v["status"] == "unavailable" for v in d.values())


def test_indices_carry_provider_source():
    from common import _CACHE
    _CACHE.clear()
    d = client.get("/api/market/indices").json()
    assert d["nifty"]["source"] == "test-fixture" and d["nifty"]["as_of"]


def test_nifty_history_returns_dated_closes_with_provenance():
    from common import _CACHE
    _CACHE.clear()
    d = client.get("/api/market/nifty-history?range=1mo").json()
    assert d["source"] == "test-fixture" and d["as_of"]
    assert len(d["points"]) >= 2 and d["last_close"] == d["points"][-1]["close"]
    dates = [p["date"] for p in d["points"]]
    assert dates == sorted(dates)


def test_nifty_history_unavailable_without_provider_data():
    from common import _CACHE
    _CACHE.clear()
    set_market_data(_dead_service())
    d = client.get("/api/market/nifty-history").json()
    assert d["status"] == "unavailable" and d["points"] == [] and "last_close" not in d


def test_nifty_history_rejects_other_ranges():
    assert client.get("/api/market/nifty-history?range=10y").status_code == 422


def test_fundamentals_unavailable_in_production_like_setup():
    set_market_data(MarketDataService([Scripted("a", None)], MemoryCache()))   # no fundamentals capability
    r = client.post("/api/opportunity", json={"symbol": "TCS"})
    assert r.status_code == 503 and r.json()["status"] == "unavailable"


def test_event_study_refuses_to_invent_earnings_dates():
    from earnings_event_study import get_earnings_event_study
    set_market_data(MarketDataService([Scripted("a", None)], MemoryCache()))
    res = get_earnings_event_study("TCS")
    assert res.total_events == 0 and "UNAVAILABLE" in res.classification


def test_earnings_predictor_runs_end_to_end(monkeypatch):
    import common
    from routers import market

    async def no_llm(*a, **k):
        return ""

    monkeypatch.setattr(common, "_groq_chat", no_llm)
    monkeypatch.setattr(market, "_fetch_single_news", lambda sym, n=6: [])
    r = client.get("/api/earnings/predict/TCS")
    assert r.status_code == 200, r.text
    body = r.json()
    assert 0 <= body["setup_score"] <= 100 and body["as_of"] and body["source"].startswith("test-fixture")
    assert body["ai_analysis"] is None and body["headlines"] == []


@pytest.mark.parametrize("method,path,body", [
    ("get", "/api/market/regime", None),
    ("post", "/api/opportunity", {"symbol": "TCS"}),
    ("post", "/api/portfolio", {"holdings": [{"symbol": "TCS", "qty": 5, "avg_cost": 90.0}]}),
    ("get", "/api/earnings/event-study/TCS", None),
])
def test_data_backed_routes_smoke(monkeypatch, method, path, body):
    import common

    async def no_llm(*a, **k):
        return ""

    monkeypatch.setattr(common, "_groq_chat", no_llm)
    r = client.get(path) if method == "get" else client.post(path, json=body)
    assert r.status_code == 200, f"{path}: {r.status_code} {r.text[:300]}"
