"""Saved portfolios: owner-only storage, validation, and per-holding headlines and filings."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import routes_portfolio
from db.portfolio_repo import PortfolioRepository
from filings.feeds import FUNDS_AND_DEBT
from main import app
from testing_auth import make_token

OTHER = "22222222-2222-2222-2222-222222222222"


def other_user() -> dict:
    return {"Authorization": f"Bearer {make_token(sub=OTHER)}"}


@pytest.fixture
def client():
    return TestClient(app)


def test_empty_portfolio(client):
    r = client.get("/api/me/portfolio")
    assert r.status_code == 200
    assert r.json() == {"holdings": [], "last_seen_at": None}


def test_save_and_reload_keeps_order_and_strips_exchange_suffix(client):
    body = {"holdings": [{"symbol": "tcs", "qty": 5, "avg_cost": 3800},
                         {"symbol": "RELIANCE.NS", "qty": 10, "avg_cost": 2800.5}]}
    assert client.put("/api/me/portfolio", json=body).status_code == 200
    got = client.get("/api/me/portfolio").json()["holdings"]
    assert [(h["symbol"], h["qty"], h["avg_cost"]) for h in got] == [("TCS", 5, 3800.0), ("RELIANCE", 10, 2800.5)]

    client.put("/api/me/portfolio", json={"holdings": [{"symbol": "INFY", "qty": 1, "avg_cost": 1400}]})
    assert [h["symbol"] for h in client.get("/api/me/portfolio").json()["holdings"]] == ["INFY"]


@pytest.mark.parametrize("holdings", [
    [{"symbol": "TCS", "qty": 1, "avg_cost": 1}, {"symbol": "TCS.NS", "qty": 2, "avg_cost": 1}],   # duplicate
    [{"symbol": "TCS", "qty": 0, "avg_cost": 1}],                                                     # zero qty
    [{"symbol": "TCS", "qty": 1, "avg_cost": -5}],                                                    # negative cost
    [{"symbol": "TCS; DROP", "qty": 1, "avg_cost": 1}],                                               # bad symbol
    [{"symbol": f"S{i}", "qty": 1, "avg_cost": 1} for i in range(51)],                                 # too many
])
def test_rejects_invalid_portfolios(client, holdings):
    assert client.put("/api/me/portfolio", json={"holdings": holdings}).status_code == 422
    assert client.get("/api/me/portfolio").json()["holdings"] == []


def test_users_never_see_or_change_each_others_holdings(client):
    client.put("/api/me/portfolio", json={"holdings": [{"symbol": "TCS", "qty": 5, "avg_cost": 3800}]})
    assert client.get("/api/me/portfolio", headers=other_user()).json()["holdings"] == []

    client.put("/api/me/portfolio", json={"holdings": [{"symbol": "INFY", "qty": 1, "avg_cost": 1}]}, headers=other_user())
    client.delete("/api/me/portfolio", headers=other_user())
    assert [h["symbol"] for h in client.get("/api/me/portfolio").json()["holdings"]] == ["TCS"]


def test_requires_sign_in(client):
    anon = {"Authorization": ""}
    for method, path in [("GET", ""), ("PUT", ""), ("DELETE", ""), ("POST", "/seen"), ("GET", "/updates")]:
        r = client.request(method, "/api/me/portfolio" + path, headers=anon, json={"holdings": []})
        assert r.status_code == 401, (method, path)


def test_delete_removes_holdings_and_visit(client):
    client.put("/api/me/portfolio", json={"holdings": [{"symbol": "TCS", "qty": 5, "avg_cost": 3800}]})
    client.post("/api/me/portfolio/seen")
    assert client.delete("/api/me/portfolio").status_code == 204
    assert client.get("/api/me/portfolio").json() == {"holdings": [], "last_seen_at": None}


def _filing(sym, minutes_ago, category="Results", headline="Financial results"):
    t = (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat()
    return {"symbol": sym, "company": sym, "category": category, "headline": headline,
            "url": f"https://nsearchives.nseindia.com/{sym}.pdf", "published_at": t}


@pytest.fixture
def stub_sources(monkeypatch):
    calls = []
    filings = [_filing("TCS", 5), _filing("TCS", 120, headline="Board meeting"), _filing("INFY", 3),
               _filing("TCS", 1, category=FUNDS_AND_DEBT), _filing("TCS", 200), _filing("TCS", 300)]

    async def snapshot():
        return {"items": filings, "fetched_at": "2026-12-23T10:00:00+00:00"}

    async def news(query, symbol, n):
        calls.append(symbol)
        if symbol != "TCS":
            return []
        t = datetime.now(timezone.utc)
        return [{"title": "TCS wins deal", "link": "https://example.test/a", "publisher": "ET Markets",
                 "time": (t - timedelta(minutes=2)).isoformat()},
                {"title": "TCS older story", "link": None, "publisher": "Mint",
                 "time": (t - timedelta(hours=5)).isoformat()}][:n]

    monkeypatch.setattr(routes_portfolio, "filings_snapshot", snapshot)
    monkeypatch.setattr(routes_portfolio, "fetch_news_feed", news)
    return calls


def test_updates_list_only_each_holdings_own_items(client, stub_sources):
    client.put("/api/me/portfolio", json={"holdings": [{"symbol": "TCS", "qty": 5, "avg_cost": 3800},
                                                       {"symbol": "RELIANCE", "qty": 1, "avg_cost": 1}]})
    body = client.get("/api/me/portfolio/updates").json()
    tcs, rel = body["holdings"]
    assert tcs["symbol"] == "TCS" and rel["symbol"] == "RELIANCE"
    assert len(tcs["filings"]) == 3                                   # capped, funds notices left out
    assert all(f["category"] != FUNDS_AND_DEBT for f in tcs["filings"])
    assert [n["title"] for n in tcs["news"]] == ["TCS wins deal", "TCS older story"]
    assert rel["news"] == [] and rel["filings"] == []                # nothing invented for a quiet stock
    assert body["filings"]["status"] == "ok" and body["filings"]["source"]
    assert body["news_source"] and body["as_of"]
    assert not any(i["new"] for i in tcs["news"] + tcs["filings"])   # first visit: nothing flagged
    assert sorted(stub_sources) == ["RELIANCE", "TCS"]


@pytest.mark.asyncio
async def test_items_after_last_visit_are_marked_new(client, stub_sources):
    from testing_auth import TEST_USER_ID
    client.put("/api/me/portfolio", json={"holdings": [{"symbol": "TCS", "qty": 5, "avg_cost": 3800}]})
    await PortfolioRepository.mark_seen(TEST_USER_ID, datetime.now(timezone.utc) - timedelta(minutes=60))
    tcs = client.get("/api/me/portfolio/updates").json()["holdings"][0]
    assert [n["new"] for n in tcs["news"]] == [True, False]
    assert [f["new"] for f in tcs["filings"]] == [True, False, False]


def test_filings_outage_is_reported_not_hidden(client, stub_sources, monkeypatch):
    async def down():
        raise HTTPException(503, detail={"status": "unavailable"})
    monkeypatch.setattr(routes_portfolio, "filings_snapshot", down)
    client.put("/api/me/portfolio", json={"holdings": [{"symbol": "TCS", "qty": 5, "avg_cost": 3800}]})
    body = client.get("/api/me/portfolio/updates").json()
    assert body["filings"]["status"] == "unavailable" and body["filings"]["as_of"]
    assert body["holdings"][0]["filings"] == [] and body["holdings"][0]["news"]


def test_seen_records_the_visit(client):
    r = client.post("/api/me/portfolio/seen")
    assert r.status_code == 200
    assert client.get("/api/me/portfolio").json()["last_seen_at"] == r.json()["last_seen_at"]
