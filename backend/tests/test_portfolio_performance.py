"""Portfolio arithmetic on fixed prices, and the endpoints around it."""
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import portfolio_performance as perf
from data import get_market_data, set_market_data
from data.base import ProviderError
from data.service import MarketDataService
from main import app
from testing_auth import make_token


def closes(values, end="2025-01-31"):
    return pd.Series([float(v) for v in values], index=pd.bdate_range(end=end, periods=len(values)))


def test_day_change_adds_rupees_and_weights_the_percentage():
    d = perf.day_change({"A": closes([100, 110]), "B": closes([200, 190])}, {"A": 10, "B": 1})
    assert (d["change"], d["change_pct"]) == (90.0, 7.5)          # +100 - 10 on a 1,200 base
    assert [h["symbol"] for h in d["holdings"]] == ["A", "B"]


def test_day_change_does_not_mix_sessions():
    d = perf.day_change({"A": closes([100, 110]), "OLD": closes([50, 500], end="2025-01-20")}, {"A": 1, "OLD": 1})
    assert d["change"] == 10.0
    assert d["left_out"] == ["OLD"]


def test_period_rebases_both_lines_and_finds_the_worst_fall():
    p = perf.period({"A": closes([100, 120, 90, 110])}, {"A": 3}, closes([50, 50, 50, 55]))
    assert [x["portfolio"] for x in p["series"]] == [100, 120, 90, 110]
    assert p["series"][-1]["benchmark"] == 110
    assert (p["change"], p["change_pct"], p["benchmark_change_pct"]) == (30.0, 10.0, 10.0)
    assert p["worst_fall"]["pct"] == -25.0
    assert p["worst_fall"]["from"] < p["worst_fall"]["to"]
    assert p["volatility_pct"] is None                              # three returns are not a volatility


def test_a_recently_listed_holding_is_left_out_and_named_not_counted_as_a_gain():
    p = perf.period({"A": closes([100] * 40), "NEW": closes([500] * 5)}, {"A": 1, "NEW": 1}, None)
    assert p["left_out"] == ["NEW"]
    assert p["change"] == 0
    assert p["worst_fall"] is None
    assert all(x["benchmark"] is None for x in p["series"])


def test_timezones_do_not_split_one_day_into_two():
    utc = pd.Series([1.0, 2.0], index=pd.DatetimeIndex(["2025-01-01T18:30:00Z", "2025-01-02T18:30:00Z"]))
    assert [str(t.date()) for t in perf.daily(utc).index] == ["2025-01-02", "2025-01-03"]


def test_concentration():
    c = perf.concentration({s: closes([v]) for s, v in {"A": 50, "B": 20, "C": 20, "D": 10}.items()}, dict.fromkeys("ABCD", 1))
    assert c == {"largest": {"symbol": "A", "pct": 50.0}, "top3_pct": 90.0, "count": 4}


@pytest.fixture
def client():
    c = TestClient(app)
    c.put("/api/me/portfolio", json={"holdings": [{"symbol": "TCS", "qty": 5, "avg_cost": 100},
                                                  {"symbol": "NOSUCH", "qty": 1, "avg_cost": 10}]})
    return c


def test_performance_endpoint_names_what_has_no_price(client):
    d = client.get("/api/me/portfolio/performance?range=1y").json()
    assert d["status"] == "ok"
    assert d["no_price"] == ["NOSUCH"]
    assert d["basis"] == "Your current holdings over this period"
    assert d["source"] == "test-fixture" and d["as_of"]
    assert d["period"]["series"][0]["portfolio"] == 100


def test_performance_is_private_and_validated(client):
    other = {"Authorization": f"Bearer {make_token(sub='22222222-2222-2222-2222-222222222222')}"}
    assert client.get("/api/me/portfolio/performance", headers=other).json()["status"] == "empty"
    assert client.get("/api/me/portfolio/performance", headers={"Authorization": ""}).status_code == 401
    assert client.get("/api/me/portfolio/performance?range=5y").status_code == 422


def test_sectors_ask_once_when_profiles_are_blocked(client):
    client.put("/api/me/portfolio", json={"holdings": [{"symbol": s, "qty": 1, "avg_cost": 1} for s in ("TCS", "INFY", "SBIN")]})
    assert client.get("/api/me/portfolio/sectors").json()["sectors"] == {"TCS": "Test", "INFY": "Test", "SBIN": "Test"}
    calls = []

    class Blocked(type(get_market_data().providers[0])):
        def fundamentals(self, symbol):
            calls.append(symbol)
            raise ProviderError("blocked")

    set_market_data(MarketDataService([Blocked()]))
    assert client.get("/api/me/portfolio/sectors").json()["status"] == "unavailable"
    assert calls == ["TCS.NS"]
