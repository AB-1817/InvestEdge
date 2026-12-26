"""Reported results behind the earnings page: provider parsing, honest gaps, and the reaction to past results."""
from datetime import datetime, timedelta, timezone

import httpx
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from data import set_market_data
from data.base import EarningsDatesResult, HistoryResult, MarketDataProvider, ProviderError, Quote, StatementsResult
from data.cache import MemoryCache
from data.providers_upstox import UpstoxProvider
from data.providers_yfinance import _periods
from data.service import MarketDataService
from main import app
from testing_auth import make_token

client = TestClient(app, headers={"Authorization": "Bearer " + make_token()})


class Master:
    def isin(self, symbol):
        return "INE002A01018" if symbol.startswith("RELIANCE") else None


def upstox(sheet_status=200, unit="crore"):
    def handler(req: httpx.Request):
        assert "/v2/fundamentals/INE002A01018/" in req.url.path
        if req.url.path.endswith("balance-sheet"):
            return httpx.Response(sheet_status, json={"data": {"units_in": unit, "history": [{"total_asset": 100, "total_liability": 60, "period": "Mar 2026"}]}})
        when = ["Sep 2026", "Jun 2026"] if req.url.params["time_period"] == "quarterly" else ["Mar 2026", "Mar 2025"]
        line = lambda c, a, b: {"category": c, "history": [{"value": a, "period": when[0]}, {"value": b, "period": when[1]}]}  # noqa: E731
        return httpx.Response(200, json={"data": {"units_in": unit, "income_statement": [line("revenue", 50, 40), line("operating_profit", 9, 9), line("net_profit", 5, -4)]}})
    return UpstoxProvider("tok", client=httpx.Client(transport=httpx.MockTransport(handler)), instruments=Master())


def test_upstox_statements():
    r = upstox().statements("RELIANCE.NS")
    assert (r.currency, r.unit, r.source) == ("INR", "crore", "upstox")
    assert r.quarters == [{"end": "2026-09", "revenue": 50, "profit": 5}, {"end": "2026-06", "revenue": 40, "profit": -4}]
    assert r.years[0] == {"end": "2026-03", "revenue": 50, "profit": 5, "net_worth": 40} and "net_worth" not in r.years[1]


def test_upstox_without_a_balance_sheet_still_gives_results_but_never_guesses_a_unit():
    assert "net_worth" not in upstox(sheet_status=403).statements("RELIANCE").years[0]
    with pytest.raises(ProviderError, match="unit"):
        upstox(unit="lakh").statements("RELIANCE")


def test_one_definition_of_revenue_is_used_for_a_whole_series():
    cols = pd.to_datetime(["2026-09-30", "2026-06-30", "2026-03-31"])
    df = pd.DataFrame([[None, 2e7, None], [3e7, 2.5e7, None], [1e7, None, None]], index=["Total Revenue", "Operating Revenue", "Net Income"], columns=cols)
    got = _periods([(df, {"revenue": ("Total Revenue", "Operating Revenue"), "profit": ("Net Income",)})], 1e7)
    assert got == [{"end": "2026-09", "revenue": 3.0, "profit": 1.0}, {"end": "2026-06", "revenue": 2.5, "profit": None}]


class Company(MarketDataProvider):
    name = "test-fixture"

    def __init__(self, newest="", fail=False, dates=()):
        self.newest, self.fail, self.dates = newest, fail, list(dates)

    def configured(self):
        return True

    def quote(self, symbol):
        return Quote(symbol, 1.0, None, None, None, self.name, "now")

    def history(self, symbol, period):
        days = pd.bdate_range("2026-01-01", periods=120)
        close = [100.0 if d < pd.Timestamp("2026-03-21") else 110.0 for d in days]
        return HistoryResult(pd.DataFrame({k: close for k in ("open", "high", "low", "close", "volume")}, index=days), self.name, "now")

    def earnings_dates(self, symbol):
        return EarningsDatesResult(self.dates, self.name, "now")

    def statements(self, symbol):
        if self.fail:
            raise ProviderError("not allowed")
        rows = [{"end": self.newest, "revenue": 1.0, "profit": None}] * 7
        return StatementsResult("USD", "million", rows, rows, self.name, "now")


def use(p):
    svc = MarketDataService([p], MemoryCache())
    set_market_data(svc)
    return svc


def test_results_keep_the_reporting_currency_and_leave_out_old_quarters():
    recent = (datetime.now(timezone.utc) - timedelta(days=90)).strftime("%Y-%m")
    use(Company(recent))
    d = client.get("/api/earnings/results/INFY").json()
    assert (d["currency"], d["unit"], len(d["quarters"]), len(d["years"])) == ("USD", "million", 5, 4) and d["quarters"][0]["profit"] is None
    use(Company("2020-06"))
    assert client.get("/api/earnings/results/INFY").json()["quarters"] == []


def test_refused_statements_never_switch_off_prices():
    svc = use(Company(fail=True))
    for _ in range(12):
        r = client.get("/api/earnings/results/INFY")
        assert r.status_code == 503 and r.json()["status"] == "unavailable"
    assert svc.quote("INFY.NS").price == 1.0


def test_weekend_results_are_measured_from_friday_to_monday():
    from earnings_event_study import get_earnings_event_study
    use(Company(dates=["2026-03-21"]))   # a Saturday; the price jumps on Monday
    e = get_earnings_event_study("HDFCBANK").event_history[0]
    assert e.reaction_pct == 10.0 and e.post_1d_gap_pct == 0.0


def test_missing_analyst_data_is_not_a_hold_or_a_fall(monkeypatch):
    import common
    from routers import market

    async def no_llm(*a, **k):
        return ""

    monkeypatch.setattr(common, "_groq_chat", no_llm)
    monkeypatch.setattr(market, "_fetch_single_news", lambda sym, n=6: [])
    use(Company())
    a = client.get("/api/earnings/predict/TCS").json()["analyst"]
    assert a["recommendation"] is None and a["upside_pct"] is None and a["counts"] is None


def test_ratings_come_with_the_count_behind_them():
    from common import analyst_view, analyst_words
    from data.providers_yfinance import _rating_counts
    df = pd.DataFrame({"period": ["0m", "-1m"], "strongBuy": [5, 9], "buy": [33, 9], "hold": [2, 9], "sell": [0, 9], "strongSell": [0, 9]})
    counts = _rating_counts(df)
    assert counts == {"strong_buy": 5, "buy": 33, "hold": 2, "sell": 0, "strong_sell": 0}
    assert _rating_counts(pd.DataFrame()) is None and _rating_counts(df[df["period"] == "-1m"]) is None
    a = analyst_view({"recommendationKey": "strong_buy", "numberOfAnalystOpinions": 40, "targetMeanPrice": 110, "currentPrice": 100, "ratingCounts": counts})
    assert a["upside_pct"] == 10.0 and analyst_words(a) == "38 of 40 analysts rate it buy or strong buy"
    assert analyst_view({"recommendationKey": "none"})["recommendation"] is None
