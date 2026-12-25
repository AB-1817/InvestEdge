"""Opportunity Radar: parsing, classification, symbol matching, honesty on failure, auth.

The XML below follows the shape of NSE's RSS feeds (hand-written, not recorded from the live service).
"""
import httpx
import pytest
from fastapi.testclient import TestClient

import common
from data.instruments import master
from filings import feeds
from main import app

client = TestClient(app)


def rss(*items: str) -> str:
    return f'<rss version="2.0"><channel><title>x</title>{"".join(items)}</channel></rss>'


def item(title, desc, pub="23-Dec-2026 17:36:56", link="https://nsearchives.nseindia.com/corporate/a.pdf"):
    return f"<item><title>{title}</title><link>{link}</link><description>{desc}</description><pubDate>{pub}</pubDate></item>"


ANN = rss(
    item("Tata Consultancy Services Limited", "Tata Consultancy Services Limited has informed the Exchange about Buyback of equity shares"),
    item("Navin Fluorine International Limited", "Navin Fluorine International Limited has informed the Exchange regarding the Trading Window closure"),
    item("Mystery Co Limited", "Something that matches no rule"),
    item("Waaree Energies Limited", "WAAREEENER: Waaree Energies Limited has informed the Exchange about Dividend declared"),
    item("Some Fund", "Some Fund has informed the Exchange about Declaration of NAV |SUBJECT: Declaration of NAV"),
)
BOARD = rss(item("Tata Consultancy Services Limited", "Financial Results |Meeting Date: 12-Jan-2027", pub="23-Dec-2026 17:20"))
RESULTS = rss(item("Gammon India Limited",
                   "RELATING TO:First Quarter |AUDITED/UNAUDITED:Unaudited |PERIOD ENDED: 30-Jun-2024", pub="03-Nov-2026 10:29:23"))
SHP = rss(item("Praxis Home Retail Limited", "AS ON DATE : 07-Dec-2026 | PR_AND_PRGRP: 5.8"))
INSIDER = rss(item("Dr. Lal Path Labs Ltd.", "TYPE OF SECURITY : Equity Shares", pub="01-May-2026 16:15"))


@pytest.fixture
def nse(monkeypatch):
    texts = {"announcements": ANN, "board_meetings": BOARD, "results": RESULTS, "shareholding": SHP, "insider_trading": INSIDER}
    async def fake(client, feed):
        v = texts[feed.key]
        if isinstance(v, Exception):
            raise v
        return v
    monkeypatch.setattr(feeds, "fetch_feed_text", fake)
    monkeypatch.setattr(master, "_by_symbol", {
        "TCS": {"instrument_key": "k1", "name": "TATA CONSULTANCY SERVICES LTD", "isin": None},
        "NAVINFLUOR": {"instrument_key": "k2", "name": "NAVIN FLUORINE INTERNATIONAL LTD", "isin": None},
    })
    common._CACHE.clear()
    yield texts
    common._CACHE.clear()


def test_classification_is_descriptive_only():
    assert feeds.classify("announcements", "about Buyback of equity shares") == "Buyback"
    assert feeds.classify("announcements", "Trading Window closure") == "Trading window / compliance"
    assert feeds.classify("announcements", "nothing known") == "Other"
    assert feeds.classify("results", "anything") == "Financial results"
    assert not any(w in " ".join(feeds.CATEGORIES).lower() for w in ("buy ", "sell", "bullish", "bearish", "watch"))


def test_time_is_converted_from_ist_to_utc_and_accepts_both_formats():
    assert feeds.parse_time("23-Dec-2026 17:36:56") == "2026-12-23T12:06:56+00:00"
    assert feeds.parse_time("02-May-2026 16:46") == "2026-05-02T11:16:00+00:00"
    assert feeds.parse_time("garbage") is None


def test_feed_parsing_skips_items_without_company_or_time():
    f = feeds.FEEDS[0]
    xml = rss(item("", "d"), item("Real Co Limited", "d", pub="not a date"), item("Ok Co Limited", "d"))
    assert [i["company"] for i in feeds.parse_feed(f, xml)] == ["Ok Co Limited"]


def test_parser_rejects_xml_entity_attacks():
    bomb = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]><rss><channel><item><title>&b;</title></item></channel></rss>'
    with pytest.raises(Exception):
        feeds.parse_feed(feeds.FEEDS[0], bomb)


@pytest.mark.parametrize("link,expected", [
    ("https://nsearchives.nseindia.com/corporate/A_1.pdf", "pdf"),
    ("https://nsearchives.nseindia.in/corporate/xbrl/CIM_158_WebXMLFile_1.xml", "xbrl"),
    ("https://nsearchives.nseindia.com/corporate/B.ZIP", "zip"),
    ("https://www.nseindia.com/companies-listing/x", "page"),
    ("", None),
])
def test_document_type_tells_pdfs_from_xbrl_data_files(link, expected):
    assert feeds.document_type(link) == expected


def test_exchange_ticker_prefix_is_used_and_hidden_from_the_headline(nse):
    body = client.get("/api/radar/filings?q=waaree").json()
    i = body["items"][0]
    assert i["symbol"] == "WAAREEENER" and not i["headline"].startswith("WAAREEENER:") and i["category"] == "Dividend"


def test_fund_nav_notices_are_hidden_by_default_but_counted(nse):
    body = client.get("/api/radar/filings").json()
    assert "Some Fund" not in {i["company"] for i in body["items"]} and body["hidden_fund_notices"] == 1
    shown = client.get("/api/radar/filings?include_funds=true").json()
    assert "Some Fund" in {i["company"] for i in shown["items"]}


def test_whole_word_matching_avoids_false_categories():
    assert feeds.classify("announcements", "operating performance update") == "Other"   # not "Credit rating"


def test_endpoint_returns_sourced_items_with_exact_symbol_matches_only(nse):
    r = client.get("/api/radar/filings")
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == feeds.SOURCE and body["as_of"] and body["status"] == "ok"
    by_company = {i["company"]: i for i in body["items"]}
    assert by_company["Tata Consultancy Services Limited"]["symbol"] == "TCS"
    assert by_company["Mystery Co Limited"]["symbol"] is None          # unknown names are not guessed
    assert all(i["url"] and i["published_at"] for i in body["items"])
    assert body["items"] == sorted(body["items"], key=lambda i: i["published_at"], reverse=True)
    assert body["feeds"]["results"]["ok"] and body["categories"]["Buyback"] == 1 and "symbol_hint" not in body["items"][0]
    assert "not investment advice" in body["note"].lower()
    assert not any(k in i for i in body["items"] for k in ("score", "signal", "recommendation"))


def test_filters(nse):
    assert {i["company"] for i in client.get("/api/radar/filings?symbol=TCS").json()["items"]} == {"Tata Consultancy Services Limited"}
    cats = {i["category"] for i in client.get("/api/radar/filings?category=Buyback").json()["items"]}
    assert cats == {"Buyback"}
    assert client.get("/api/radar/filings?q=gammon").json()["total"] == 1
    assert client.get("/api/radar/filings?category=Moonshot").status_code == 400
    assert client.get("/api/radar/filings?symbol=../etc").status_code in (400, 422)


def test_one_failing_feed_is_reported_not_hidden(nse):
    nse["results"] = httpx.ConnectError("down")
    body = client.get("/api/radar/filings").json()
    assert body["feeds"]["results"] == {"label": "Financial results", "ok": False, "count": 0, "error": "ConnectError"}
    assert body["feeds"]["announcements"]["ok"] and body["total"] > 0


def test_all_feeds_failing_is_503_unavailable_not_empty_success(nse):
    for k in list(nse):
        nse[k] = httpx.ConnectError("down")
    r = client.get("/api/radar/filings")
    assert r.status_code == 503
    d = r.json()["detail"]
    assert d["status"] == "unavailable" and d["source"] == feeds.SOURCE and d["as_of"]


def test_requires_sign_in(nse):
    assert client.get("/api/radar/filings", headers={"Authorization": ""}).status_code == 401


def test_a_refusal_from_nse_names_its_http_status(nse):
    req = httpx.Request("GET", "https://nsearchives.nseindia.com/content/RSS/x.xml")
    for k in list(nse):
        nse[k] = httpx.HTTPStatusError("forbidden", request=req, response=httpx.Response(403, request=req))
    d = client.get("/api/radar/filings").json()["detail"]
    assert "NSE answered HTTP 403" in d["reason"]
