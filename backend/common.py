"""Helpers shared by the routers: symbol/DF helpers, response cache, LLM text helper, news fetch."""
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List

import numpy as np
import pandas as pd

import llm_client
from config import get_settings
from data import get_market_data
from symbols import validate_symbol

logger = logging.getLogger("investedge")


_CACHE: Dict[str, dict] = {}

def nse(symbol: str) -> str:
    s = validate_symbol(symbol)
    if not s.endswith(".NS") and not s.endswith(".BO"):
        return s + ".NS"
    return s

def sf(val):
    if val is None:
        return None
    try:
        f = float(val)
        return None if np.isnan(f) or np.isinf(f) else round(f, 2)
    except Exception:
        return None

def flatten_cols(df):
    df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
    return df.rename(columns={
        "Open": "open", "High": "high", "Low": "low",
        "Close": "close", "Volume": "volume", "Adj Close": "adj_close"
    })



def _ohlcv(symbol: str, period: str) -> pd.DataFrame:
    """Daily OHLCV from the market-data layer. Raises DataUnavailable (503) / SymbolNotFound (404)."""
    r = get_market_data().history(symbol, period)
    df = r.frame.copy()
    df.attrs["source"], df.attrs["as_of"] = r.source, r.as_of
    return df


def _fundamentals(symbol: str) -> dict:
    """Fundamentals/analyst fields. Only a dev provider supplies them today, so production gets 503."""
    return get_market_data().fundamentals(symbol).info


# ─── In-memory Cache & Warmup ──────────────────────────────────────────────────


def analyst_view(info: dict) -> dict[str, Any]:
    """What analysts say, as the provider reports it. The one-word label is an average and can sound stronger than the
    ratings behind it, so the counts travel with it. Missing stays None: no data is not a "hold"."""
    label = info.get("recommendationKey")
    target, price = sf(info.get("targetMeanPrice")), sf(info.get("currentPrice") or info.get("regularMarketPrice"))
    return {
        "recommendation": label if label and label != "none" else None,
        "counts": info.get("ratingCounts"),
        "num_analysts": info.get("numberOfAnalystOpinions") or None,
        "target_mean": target, "target_high": sf(info.get("targetHighPrice")), "target_low": sf(info.get("targetLowPrice")),
        "price": price,
        "upside_pct": round((target / price - 1) * 100, 2) if target and price and price > 0 else None,
        "collected_by": "Yahoo Finance",   # the only provider that supplies ratings
    }


def analyst_words(a: dict[str, Any]) -> str:
    """"25 of 28 analysts rate it buy or strong buy"."""
    c = a["counts"]
    if c:
        return f"{c['buy'] + c['strong_buy']} of {sum(c.values())} analysts rate it buy or strong buy"
    return f"The average rating is '{str(a['recommendation']).replace('_', ' ')}' ({a['num_analysts'] or 'an unknown number of'} analysts)"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def unavailable(source: str, reason: str = "") -> dict:
    out = {"status": "unavailable", "as_of": _now_iso(), "source": source}
    if reason:
        out["reason"] = reason
    return out

def get_cached(key: str):
    item = _CACHE.get(key)
    if item and time.time() < item["expires_at"]:
        return item["data"]
    return None

def set_cached(key: str, data: Any, ttl_seconds: int = 300):
    _CACHE[key] = {
        "data": data,
        "expires_at": time.time() + ttl_seconds
    }

# ─── Shared AI helpers (used by innovation endpoints below) ───────────────────

def _clean_ai_output(raw: str) -> str:
    if not raw:
        return ""
    import re as _re
    cleaned = _re.sub(r"<think>.*?</think>", "", raw, flags=_re.DOTALL).strip()
    if "<think>" in cleaned:
        cleaned = _re.sub(r"<think>.*", "", cleaned, flags=_re.DOTALL).strip()
    cleaned = cleaned.replace("<think>", "").replace("</think>", "").strip()
    cleaned = (
        cleaned.replace("\u2011", "-")
        .replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u202f", " ")
        .replace("\u00a0", " ")
    )
    return cleaned

async def _groq_chat(prompt: str, system: str = "You are a financial analyst AI.") -> str:
    """Short text generation via the shared LLM client. Returns "" (and logs) when the LLM is unavailable;
    callers must then report the field as unavailable rather than invent text."""
    try:
        return _clean_ai_output(await llm_client.complete(prompt, system, endpoint="llm/text", max_tokens=500))
    except llm_client.LLMError as e:
        logger.warning("LLM text generation failed: %s", e.detail)
        return ""

def _fetch_single_news(sym: str, max_per: int = 6) -> List[dict]:
    articles: List[dict] = []
    st = get_settings()
    if st.is_production or not st.allow_yfinance:
        # No licensed news feed is integrated; scraped Yahoo headlines are dev-only.
        return articles
    try:
        import yfinance as yf
        t = yf.Ticker(sym)
        for n in (t.news or [])[:max_per]:
            content = n.get("content") or {}
            title = content.get("title") or n.get("title", "")
            publisher = (content.get("provider") or {}).get("displayName", "") or n.get("publisher", "")
            if title:
                articles.append({
                    "title": title,
                    "publisher": publisher or "Financial News",
                    "symbol": sym.replace(".NS", "").replace(".BO", "").replace("^NSEI", "NIFTY 50"),
                    "time": content.get("pubDate") or content.get("displayTime"),
                    "link": ((content.get("canonicalUrl") or {}).get("url") or None),
                    "source": "Yahoo Finance",
                })
    except Exception as exc:
        logger.warning("yfinance news fetch failed: %s", exc)
    return articles
