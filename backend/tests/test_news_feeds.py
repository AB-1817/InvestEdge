"""Market headlines from publisher RSS: parsing, ordering, de-duplication, filtering, honesty on failure.

The XML is hand-written in the shape of the publishers' RSS 2.0 feeds, not recorded from them.
"""
import asyncio

import httpx
import pytest

import common
import news_feeds
from routers import news


def rss(*items: str) -> str:
    return f'<rss version="2.0"><channel><title>x</title>{"".join(items)}</channel></rss>'


def item(title: str, pub: str, link: str = "https://example.test/a") -> str:
    return f"<item><title>{title}</title><link>{link}</link><pubDate>{pub}</pubDate></item>"


ET_XML = rss(
    item("Sensex ends higher as IT stocks gain", "Wed, 23 Dec 2026 17:59:14 +0530"),
    item("Market fails to hold on to day#39;s gains", "Wed, 23 Dec 2026 15:40:00 +0530"),
    item("No date here", ""),
)
MINT_XML = rss(
    item("TCS Q3 results date announced", "Wed, 23 Dec 2026 18:47:52 +0530", "https://www.livemint.com/x"),
    item("Sensex ends higher as IT stocks gain!", "Wed, 23 Dec 2026 17:30:00 +0530"),
    item("Old story", "Mon, 21 Dec 2026 09:00:00 +0530", "http://insecure.test/x"),
)


def test_parse_feed_cleans_titles_and_skips_undated():
    feed = news_feeds.FEEDS[0]
    items = news_feeds.parse_feed(feed, ET_XML)
    assert [i["title"] for i in items] == ["Sensex ends higher as IT stocks gain", "Market fails to hold on to day's gains"]
    assert items[0]["time"] == "2026-12-23T12:29:14+00:00"
    assert items[0]["publisher"] == feed.publisher and items[0]["link"] == "https://example.test/a"


def test_non_https_links_are_dropped():
    items = news_feeds.parse_feed(news_feeds.FEEDS[1], MINT_XML)
    assert items[-1]["link"] is None


def test_merge_sorts_newest_first_and_dedupes():
    a = news_feeds.parse_feed(news_feeds.FEEDS[0], ET_XML)
    b = news_feeds.parse_feed(news_feeds.FEEDS[1], MINT_XML)
    merged = news_feeds.merge(a + b)
    titles = [m["title"] for m in merged]
    assert titles[0] == "TCS Q3 results date announced"
    assert titles.count("Sensex ends higher as IT stocks gain") + titles.count("Sensex ends higher as IT stocks gain!") == 1
    times = [m["time"] for m in merged]
    assert times == sorted(times, reverse=True)


def test_matches_whole_words_only():
    assert news_feeds.matches("TCS Q3 results date announced", ["TCS"])
    assert not news_feeds.matches("Fintech stocks rally", ["tech"])


def test_short_capitals_match_case_sensitively():
    assert news_feeds.matches("IT stocks slide on US tariff fears", ["IT"])
    assert not news_feeds.matches("Is it time to buy gold?", ["IT"])


def test_search_needs_every_distinctive_word():
    assert news_feeds.matches("HDFC Bank shares slip after Q3 update", ["HDFC", "Bank"], require_all=True)
    assert not news_feeds.matches("Bank of Baroda raises lending rates", ["HDFC", "Bank"], require_all=True)


def test_query_terms_drop_generic_words():
    assert news._query_terms("HDFC Bank Q3 risks") == ["HDFC", "Bank"]
    assert news._query_terms("IT sector outlook") == ["IT"]
    assert news._query_terms("Nifty 50 technicals") == ["Nifty"]
    assert news._query_terms("what is the latest market news") == []


@pytest.fixture
def feeds(monkeypatch):
    common._CACHE.clear()
    bodies = {news_feeds.FEEDS[0].key: ET_XML, news_feeds.FEEDS[1].key: MINT_XML}

    async def fake_fetch(client, feed):
        if feed.key not in bodies:
            raise httpx.ConnectError("down")
        return bodies[feed.key]

    monkeypatch.setattr(news_feeds, "fetch_feed_text", fake_fetch)
    monkeypatch.setattr(news, "_fetch_single_news", lambda sym, n=6: [])
    yield
    common._CACHE.clear()


def test_load_reports_failed_feeds(feeds):
    data = asyncio.run(news_feeds.load_headlines())
    assert data["feeds"]["et_markets"]["ok"] and not data["feeds"]["bs_markets"]["ok"]
    assert data["items"]


def test_market_feed_is_newest_first(feeds):
    out = asyncio.run(news.fetch_news_feed("", None, 3))
    assert out[0]["title"] == "TCS Q3 results date announced"
    assert len(out) == 3


def test_query_filter_returns_only_matches(feeds):
    out = asyncio.run(news.fetch_news_feed("what about TCS results", None, 8))
    assert [a["title"] for a in out] == ["TCS Q3 results date announced"]


def test_query_ignores_headlines_sharing_only_a_generic_word(feeds):
    out = asyncio.run(news.fetch_news_feed("TCS results risks", None, 8))
    assert [a["title"] for a in out] == ["TCS Q3 results date announced"]
    assert asyncio.run(news.fetch_news_feed("Infosys results", None, 8)) == []


def test_api_reads_the_query_parameter(feeds):
    from fastapi.testclient import TestClient

    from main import app
    r = TestClient(app).get("/api/news", params={"query": "TCS"})  # a public route
    assert [a["title"] for a in r.json()["articles"]] == ["TCS Q3 results date announced"]


def test_unmatched_query_is_empty_not_unrelated(feeds):
    assert asyncio.run(news.fetch_news_feed("Zomato", None, 8)) == []


def test_all_feeds_down_is_empty(monkeypatch):
    common._CACHE.clear()

    async def down(client, feed):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(news_feeds, "fetch_feed_text", down)
    monkeypatch.setattr(news, "_fetch_single_news", lambda sym, n=6: [])
    assert asyncio.run(news.fetch_news_feed("", None, 8)) == []


def test_setting_turns_feeds_off(feeds, monkeypatch):
    monkeypatch.setenv("PUBLISHER_RSS_NEWS", "false")
    from config import get_settings
    get_settings.cache_clear()
    try:
        assert asyncio.run(news.fetch_news_feed("", None, 8)) == []
    finally:
        get_settings.cache_clear()
