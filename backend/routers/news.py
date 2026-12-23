import asyncio
import logging
import os
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

import common
from common import _fetch_news_titles, _fetch_single_news, _now_iso, get_cached, nse, set_cached, unavailable
from symbols import Symbol, validate_symbol

logger = logging.getLogger("investedge")
router = APIRouter()

# ─── 8. Live News Feed & AI Intelligence Stream ──────────────────────────────

async def fetch_news_feed(query: str = "", symbol: Optional[str] = None, max_articles: int = 8) -> List[dict]:
    cache_key = f"news_feed_{query}_{symbol}"
    cached = get_cached(cache_key)
    if cached:
        return cached

    symbols = []
    if symbol:
        symbols.append(nse(symbol))
    elif query:
        q_upper = query.upper()
        for s in ["RELIANCE", "TCS", "HDFCBANK", "INFY", "TATAMOTORS", "SBIN"]:
            if s in q_upper:
                symbols.append(nse(s))
        if not symbols:
            symbols = ["^NSEI", "RELIANCE.NS", "HDFCBANK.NS", "TCS.NS"]
    else:
        symbols = ["HDFCBANK.NS", "RELIANCE.NS", "TCS.NS", "TATAMOTORS.NS"]

    sem = asyncio.Semaphore(5)
    async def _fetch_sym(sym: str):
        async with sem:
            return await asyncio.to_thread(_fetch_single_news, sym, 3)

    results = await asyncio.gather(*[_fetch_sym(sym) for sym in symbols])
    all_articles = [a for sub in results for a in sub]

    if all_articles:
        set_cached(cache_key, all_articles, ttl_seconds=300)
    return all_articles[:max_articles]

@router.get("/api/news")
async def get_news(query: str = Query(default="", max_length=200), symbol: Optional[str] = Query(default=None)):
    if symbol:
        symbol = validate_symbol(symbol)
    articles = await fetch_news_feed(query, symbol, 8)
    if not articles:
        return {**unavailable("Yahoo Finance News Feed"), "query": query, "symbol": symbol, "total": 0, "articles": []}
    return {
        "query": query,
        "symbol": symbol,
        "total": len(articles),
        "articles": articles,
        "source": "Yahoo Finance News Feed",
        "as_of": _now_iso(),
    }

@router.get("/api/news/stream")
async def intelligence_stream():
    cached = get_cached("intelligence_stream")
    if cached:
        return cached

    headlines = await _fetch_news_titles(["^NSEI", "HDFCBANK.NS", "RELIANCE.NS", "TCS.NS"], 2)
    titles = [h["title"] for h in headlines[:4]]
    if not titles:
        raise HTTPException(503, detail=unavailable("Yahoo Finance News Feed", "no headlines retrieved"))

    prompt = (
        "Here are the latest headlines from Indian financial markets:\n"
        + "\n".join(f"- {t}" for t in titles)
        + "\n\nSummarize these headlines in 2 neutral, factual sentences. Do not give recommendations."
    )
    stream_text = await common._groq_chat(prompt, system="You summarize market headlines neutrally. Output only the 2-sentence summary.")
    if not stream_text:
        raise HTTPException(503, detail=unavailable("LLM (Groq)", "summary generation failed"))

    data = {"text": stream_text, "headlines": titles, "source": "Yahoo Finance News Feed + LLM summary", "as_of": _now_iso()}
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
        raise HTTPException(503, detail=unavailable("Yahoo Finance News Feed", "no headlines retrieved"))

    prompt = (
        f"Summarize the latest news for: '{req.query or req.symbol or 'Indian Equity Markets'}'.\n"
        f"Headlines:\n" + "\n".join(f"- {t}" for t in titles) + "\n\n"
        "Provide 3 neutral bullets: 1. Core development, 2. Tone of coverage (positive/negative/mixed, based only on the headlines), 3. Risks or events to watch. No buy/sell recommendations."
    )
    summary = await common._groq_chat(prompt, system="You summarize financial news factually and neutrally, citing only the headlines given.")
    if not summary:
        raise HTTPException(503, detail=unavailable("LLM (Groq)", "summary generation failed"))

    return {
        "query": req.query,
        "symbol": req.symbol,
        "article_count": len(articles),
        "summary": summary,
        "articles": articles,
        "source": "Yahoo Finance News Feed + LLM summary",
        "as_of": _now_iso(),
    }
