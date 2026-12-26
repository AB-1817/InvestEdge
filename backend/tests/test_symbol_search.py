"""Company search over the instrument list."""
import pytest
from fastapi.testclient import TestClient

import symbols
from data.instruments import InstrumentMaster
from main import app
from routers import search

ROWS = [("RELIANCE", "RELIANCE INDUSTRIES LTD"), ("RELINFRA", "RELIANCE INFRASTRUCTURE LTD"), ("RPOWER", "RELIANCE POWER LTD"),
        ("HDFCBANK", "HDFC BANK LTD"), ("ICICIBANK", "ICICI BANK LTD"), ("TCS", "TATA CONSULTANCY SERV LT")]


@pytest.fixture
def loaded(monkeypatch):
    monkeypatch.setattr(symbols, "_master", None)
    m = InstrumentMaster()
    m.load_rows([{"segment": "NSE_EQ", "instrument_type": "EQ", "trading_symbol": s, "name": n, "instrument_key": s} for s, n in ROWS])
    monkeypatch.setattr(search, "master", m)
    yield m
    symbols._master = None


def _find(q):
    r = TestClient(app).get("/api/symbols/search", params={"q": q})
    assert r.status_code == 200, r.text
    return [x["symbol"] for x in r.json()["results"]]


def test_finds_companies_by_symbol_and_by_name(loaded):
    assert _find("reliance") == ["RELIANCE", "RPOWER", "RELINFRA"]
    assert _find("bank") == ["HDFCBANK", "ICICIBANK"]
    assert _find("tata cons") == ["TCS"]
    assert _find("zzz") == []
    assert loaded.name_of("TCS.NS") == "TATA CONSULTANCY SERV LT"


def test_search_says_so_when_the_company_list_is_missing(monkeypatch):
    monkeypatch.setattr(search, "master", InstrumentMaster())
    r = TestClient(app).get("/api/symbols/search", params={"q": "tcs"})
    assert r.status_code == 503 and r.json()["detail"]["status"] == "unavailable"


def test_search_needs_sign_in():
    assert TestClient(app).get("/api/symbols/search", params={"q": "tcs"}, headers={"Authorization": ""}).status_code == 401
