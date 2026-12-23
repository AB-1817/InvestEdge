import asyncio
import logging
import os
import re
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

import common
import news_feeds
from common import _fetch_single_news, _now_iso, get_cached, nse, set_cached, unavailable
from config import get_settings
from data.instruments import master
from symbols import Symbol, validate_symbol

logger = logging.getLogger("investedge")
router = APIRouter()

# ─── 8. Live News Feed & AI Intelligence Stream ──────────────────────────────

# Words that describe what someone wants to know, not who or what it is about. Dropped from searches.
STOP_WORDS = {
    "a", "an", "the", "and", "or", "of", "on", "in", "for", "to", "is", "are", "was", "how", "why", "what", "when",
    "with", "from", "that", "this", "about", "does", "doing", "should", "will", "have", "been", "were", "they", "me",
    "news", "latest", "today", "recent", "market", "markets", "stock", "stocks", "share", "shares", "india", "indian",
    "risk", "risks", "outlook", "sector", "sectors", "result", "results", "earnings", "quarter", "quarterly",
    "technical", "technicals", "analysis", "update", "updates", "view", "views", "performance", "price", "prices",
    "target", "targets", "forecast", "prediction", "trend", "trends", "impact", "sentiment", "company", "companies",
    "buy", "sell", "hold", "guidance", "q1", "q2", "q3", "q4", "h1", "h2", "fy", "ltd", "limited",
}
_PERIOD = re.compile(r"^(q[1-4]|h[12]|fy\d{0,4}|\d+)$", re.I)


def _company_terms(symbol: str) -> List[str]:
    rec = master._by_symbol.get(symbol) or {}
    name = re.sub(r"\b(limited|ltd\.?)$", "", (rec.get("name") or "").strip(), flags=re.I).strip()
    return [t for t in (symbol, name) if t]


def _query_terms(query: str) -> List[str]:
    """Distinctive words of a search; a headline must contain all of them. Two-letter words count only in
    capitals (IT, AI), so ordinary words like "it" or "on" never become filters."""
    out = []
    for w in re.findall(r"[A-Za-z][A-Za-z0-9&.-]*|\d+", query):
        w = w.strip(".-")
        if not w or w.lower() in STOP_WORDS or _PERIOD.match(w):
            continue
        if len(w) < 3 and not w.isupper():
            continue
        out.append(w)
    return out


async def _publisher_headlines() -> List[dict]:
    if not get_settings().publisher_rss_news:
        return []
    cached = get_cached("publisher_headlines")
    if cached is not None:
        return cached
    data = await news_feeds.load_headlines()
    if data["items"]:
        set_cached("publisher_headlines", data["items"], ttl_seconds=300)
    return data["items"]


async def fetch_news_feed(query: str = "", symbol: Optional[str] = None, max_articles: int = 8) -> List[dict]:
    """Newest first. Market-wide: publisher feeds. For a symbol or query: matching publisher headlines plus
    Yahoo's per-ticker items (development only); with no match, an empty list rather than unrelated stories."""
    cache_key = f"news_feed_{query}_{symbol}"
    cached = get_cached(cache_key)
    if cached:
        return cached[:max_articles]

    headlines = await _publisher_headlines()
    if symbol:
        terms, require_all = _company_terms(symbol), False
    else:
        terms, require_all = _query_terms(query), True
    if not terms:  # market-wide, or a search with nothing specific in it
        articles = list(headlines)
    else:
        articles = [a for a in headlines if news_feeds.matches(a["title"], terms, require_all)]

    tickers: List[str] = []
    compact = re.sub(r"[^A-Z]", "", query.upper())
    if symbol:
        tickers = [nse(symbol)]
    elif query:
        tickers = [nse(s) for s in ["RELIANCE", "TCS", "HDFCBANK", "INFY", "SBIN", "ICICIBANK"] if s in compact]
    elif not articles:
        tickers = ["^NSEI", "HDFCBANK.NS", "RELIANCE.NS", "TCS.NS"]
    if tickers:
        yahoo = await asyncio.gather(*[asyncio.to_thread(_fetch_single_news, t, 6) for t in tickers])
        extra = [a for sub in yahoo for a in sub]
        if symbol or query:
            # Yahoo's per-ticker lists carry loosely related stories; keep only those naming the company.
            names = [n for t in tickers for n in _company_terms(t.replace(".NS", ""))]
            extra = [a for a in extra if news_feeds.matches(a["title"], names)]
        articles = news_feeds.merge(articles + extra)

    if articles:
        set_cached(cache_key, articles, ttl_seconds=300)
    return articles[:max_articles]


def _feed_source(articles: List[dict]) -> str:
    pubs = sorted({a.get("publisher") or a.get("source") or "" for a in articles} - {""})
    return "Headlines from " + ", ".join(pubs) if pubs else news_feeds.SOURCE

@router.get("/api/news")
async def get_news(query: str = Query(default="", max_length=200), symbol: Optional[str] = Query(default=None)):
    if symbol:
        symbol = validate_symbol(symbol)
    articles = await fetch_news_feed(query, symbol, 8)
    if not articles:
        return {**unavailable(news_feeds.SOURCE), "query": query, "symbol": symbol, "total": 0, "articles": []}
    return {
        "query": query,
        "symbol": symbol,
        "total": len(articles),
        "articles": articles,
        "source": _feed_source(articles),
        "as_of": _now_iso(),
    }

@router.get("/api/news/stream")
async def intelligence_stream():
    cached = get_cached("intelligence_stream")
    if cached:
        return cached

    headlines = await fetch_news_feed("", None, 8)
    titles = [h["title"] for h in headlines[:6]]
    if not titles:
        raise HTTPException(503, detail=unavailable(news_feeds.SOURCE, "no headlines retrieved"))

    prompt = (
        "Here are the latest headlines from Indian financial markets:\n"
        + "\n".join(f"- {t}" for t in titles)
        + "\n\nSummarize these headlines in 2 neutral, factual sentences. Do not give recommendations."
    )
    stream_text = await common._groq_chat(prompt, system="You summarize market headlines neutrally. Output only the 2-sentence summary.")
    if not stream_text:
        raise HTTPException(503, detail=unavailable("LLM", "summary generation failed"))

    data = {"text": stream_text, "headlines": titles, "source": _feed_source(headlines[:6]) + " + LLM summary", "as_of": _now_iso()}
    set_cached("intelligence_stream", data, ttl_seconds=300)
    return data

class SynthesisReq(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    symbol: Optional[Symbol] = None

@router.post("/api/news/synthesize")
async def synthesize_news(req: SynthesisReq):
    use_vector = os.getenv("USE_VECTOR_RAG", "false").lower() in ("true", "1", "yes")
    if use_vector:
        try:
            from rag.retriever import Retriever
            retriever = Retriever()
            rag = await retriever.answer_with_rag(req.query, symbol=req.symbol, k=4)
            return {
                "query": req.query,
                "symbol": req.symbol,
                "status": rag.status,
                "article_count": len(rag.citations),
                "summary": rag.answer,
                "refusal_reason": rag.refusal_reason,
                "citations": [c.model_dump() for c in rag.citations],
                "disclaimer": rag.disclaimer,
                "vector_rag_active": True,
                "source": rag.source,
                "as_of": rag.as_of,
            }
        except Exception as e:
            logger.warning("Vector RAG synthesis failed, using live headlines instead: %s", e)

    articles = await fetch_news_feed(req.query, req.symbol, 6)
    titles = [a["title"] for a in articles]
    if not titles:
        raise HTTPException(503, detail=unavailable(news_feeds.SOURCE, "no recent headlines match this question"))

    prompt = (
        f"Summarize the latest news for: '{req.query or req.symbol or 'Indian Equity Markets'}'.\n"
        f"Headlines:\n" + "\n".join(f"- {t}" for t in titles) + "\n\n"
        "Provide 3 neutral bullets: 1. Core development, 2. Tone of coverage (positive/negative/mixed, based only on the headlines), 3. Risks or events to watch. No buy/sell recommendations."
    )
    summary = await common._groq_chat(prompt, system="You summarize financial news factually and neutrally, citing only the headlines given.")
    if not summary:
        raise HTTPException(503, detail=unavailable("LLM", "summary generation failed"))

    return {
        "query": req.query,
        "symbol": req.symbol,
        "article_count": len(articles),
        "summary": summary,
        "articles": articles,
        "source": _feed_source(articles) + " + LLM summary",
        "as_of": _now_iso(),
    }
