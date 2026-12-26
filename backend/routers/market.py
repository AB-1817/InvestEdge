import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import pandas as pd
from fastapi import APIRouter, HTTPException

import common
from common import _fetch_single_news, _fundamentals, _now_iso, _ohlcv, get_cached, nse, set_cached, sf, unavailable
from data import get_market_data
from indicators import _atr, _ema, _rsi
from symbols import validate_symbol

logger = logging.getLogger("investedge")
router = APIRouter()

from earnings_event_study import get_earnings_event_study  # noqa: E402

# ─── 5. Innovation 2: Real-time Market Regime Detector ─────────────────────────

@router.get("/api/market/regime")
async def market_regime() -> dict[str, Any]:
    try:
        df = _ohlcv("^NSEI", "1y")
        regime_src, regime_as_of = df.attrs["source"], df.attrs["as_of"]
        close = df["close"]
        high  = df["high"]
        low   = df["low"]

        df["ema20"] = _ema(close, 20)
        df["ema50"] = _ema(close, 50)
        df["rsi"]   = _rsi(close, 14)
        df["atr"]   = _atr(high, low, close)

        n = len(df) - 1
        nifty_p = float(close.iloc[n])
        ema20   = float(df["ema20"].iloc[n])
        ema50   = float(df["ema50"].iloc[n])
        rsi     = float(df["rsi"].iloc[n])
        atr     = float(df["atr"].iloc[n])
        atr_pct = (atr / nifty_p) * 100

        ret_20d = float((close.iloc[n] - close.iloc[max(0, n-20)]) / close.iloc[max(0, n-20)] * 100)
        ret_60d = float((close.iloc[n] - close.iloc[max(0, n-60)]) / close.iloc[max(0, n-60)] * 100)

        if nifty_p > ema20 > ema50 and rsi > 55 and ret_20d > 1.5:
            regime = "Bull Run"
            desc = "The Nifty 50 is above its 20- and 50-day averages, with RSI above 55 and a 20-session gain of more than 1.5%."
            color = "#16a34a"
        elif nifty_p < ema20 < ema50 and rsi < 45 and ret_20d < -1.5:
            regime = "Bear Phase"
            desc = "The Nifty 50 is below its 20- and 50-day averages, with RSI below 45 and a 20-session fall of more than 1.5%."
            color = "#dc2626"
        elif atr_pct > 1.2 or (abs(ret_20d) > 3.5 and abs(ret_60d) < 2):
            regime = "High Volatility"
            desc = "Daily ranges are wide for the index, or the last 20 sessions moved sharply while the last 60 went nowhere."
            color = "#7c3aed"
        else:
            regime = "Sideways Chop"
            desc = "The Nifty 50 meets none of the trend or volatility rules, so no clear direction is showing."
            color = "#d97706"

        prompt = (
            f"The Indian stock market (Nifty 50) is currently classified as '{regime}'.\n"
            f"Nifty 50: {nifty_p:.1f}, EMA 20: {ema20:.1f}, EMA 50: {ema50:.1f}, RSI: {rsi:.1f}, ATR%: {atr_pct:.2f}%, 20d return: {ret_20d:.1f}%.\n"
            f"In 2-3 sentences, explain in plain language which of these readings led to that label and what they measure. "
            f"Do not recommend trades, sectors, allocations or strategies, and do not predict what happens next."
        )
        ai_insight: str | None = await common._groq_chat(prompt, system="You explain market indicators neutrally for research and education. Never give investment advice.")
        if not ai_insight:
            ai_insight = None

        return {
            "regime": regime,
            "description": desc,
            "color": color,
            "metrics": {
                "nifty": sf(nifty_p),
                "ema20": sf(ema20),
                "ema50": sf(ema50),
                "rsi": sf(rsi),
                "atr": sf(atr),
                "atr_pct": sf(atr_pct),
                "ret_20d": sf(ret_20d),
                "ret_60d": sf(ret_60d),
            },
            "ai_insight": ai_insight,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source": regime_src,
            "as_of": regime_as_of,
        }
    except Exception as e:
        raise HTTPException(500, f"Market regime error: {e!s}") from None

# ─── 6. Innovation 3: AI Earnings Surprise Predictor ─────────────────────────

@router.get("/api/earnings/predict/{symbol}")
async def earnings_predictor(symbol: str):
    ticker = nse(symbol)
    try:
        df = _ohlcv(ticker, "3mo")
        px_src = df.attrs["source"]
        close = df["close"]
        vol   = df["volume"]
        n = len(df) - 1

        ret_10d = float((close.iloc[n] - close.iloc[max(0, n-10)]) / close.iloc[max(0, n-10)] * 100)
        avg_vol = float(vol.tail(20).mean())
        cur_vol = float(vol.iloc[n])
        vol_ratio = (cur_vol / avg_vol) if avg_vol > 0 else 1.0

        try:
            info = _fundamentals(ticker)
        except HTTPException:
            info = {}
        rec          = info.get("recommendationKey") or None
        target, cur_price = info.get("targetMeanPrice"), info.get("currentPrice")
        upside       = sf((target - cur_price) / cur_price * 100) if target and cur_price else None
        num_analysts = info.get("numberOfAnalystOpinions", 0)
        earnings_growth = sf((info.get("earningsGrowth") or 0) * 100)

        # Headlines come from the dev-only news source; empty in production (no licensed feed).
        news_articles = [a["title"] for a in await asyncio.to_thread(_fetch_single_news, ticker, 6)]

        bull_keywords = ["beat", "growth", "strong", "surge", "record", "profit", "rallies", "upgrade", "outperform"]
        bear_keywords = ["miss", "weak", "fall", "loss", "decline", "drop", "downgrade", "probe", "cut", "penalty"]
        bull_news = sum(1 for title in news_articles if any(w in title.lower() for w in bull_keywords))
        bear_news = sum(1 for title in news_articles if any(w in title.lower() for w in bear_keywords))
        news_score = bull_news - bear_news

        score = 50
        factors = []

        if ret_10d > 3:
            score += 10
            factors.append({"factor": "Recent price strength", "pts": "+10", "desc": f"10-day return +{ret_10d:.1f}%"})
        elif ret_10d < -3:
            score -= 10
            factors.append({"factor": "Recent price weakness", "pts": "-10", "desc": f"10-day return {ret_10d:.1f}%"})

        if vol_ratio > 1.4:
            score += 8
            factors.append({"factor": "Elevated volume", "pts": "+8", "desc": f"Volume {vol_ratio:.1f}x of 20-day average — elevated trading activity"})

        if news_score > 0:
            score += 10
            factors.append({"factor": "News sentiment", "pts": "+10", "desc": f"{bull_news} positive-keyword headlines vs {bear_news} negative-keyword headlines"})
        elif news_score < 0:
            score -= 10
            factors.append({"factor": "News sentiment headwind", "pts": "-10", "desc": f"{bear_news} negative-keyword headlines vs {bull_news} positive-keyword headlines"})

        if rec in ("buy", "strong_buy"):
            score += 5
            factors.append({"factor": "Analyst consensus", "pts": "+5", "desc": f"Analyst consensus rating is buy-side per Yahoo Finance ({num_analysts} analysts)"})

        if earnings_growth and earnings_growth > 15:
            score += 10
            factors.append({"factor": "Earnings growth trend", "pts": "+10", "desc": f"YoY earnings growth {earnings_growth:.0f}%"})
        elif earnings_growth and earnings_growth < 0:
            score -= 12
            factors.append({"factor": "Earnings contraction", "pts": "-12", "desc": f"YoY earnings fell {earnings_growth:.0f}%"})

        setup_score = max(0, min(100, score))

        if setup_score >= 65:
            verdict = "Positive setup"
        elif setup_score <= 35:
            verdict = "Negative setup"
        else:
            verdict = "Neutral"

        prompt = (
            f"Analyze earnings setup for {symbol.upper()} on NSE India.\n"
            f"Heuristic setup score: {setup_score}/100 ({verdict}). This is an uncalibrated rule-based score, not a probability.\n"
            f"10-day return: {ret_10d:.1f}%, Volume ratio: {vol_ratio:.2f}x, News bull/bear: {bull_news}/{bear_news}, Analyst: {rec or 'not available'}, Upside to analyst target: {'not available' if upside is None else f'{upside}%'}.\n"
            f"Recent headlines: {'; '.join(news_articles[:3]) if news_articles else 'None'}.\n"
            f"Write 2-3 neutral, factual sentences describing the data above and 1 risk to monitor. Do not recommend buying or selling."
        )
        ai_analysis: str | None = await common._groq_chat(prompt, system="You describe Indian equity data neutrally for research and education. Never give buy/sell advice.")
        if not ai_analysis:
            ai_analysis = None

        # Fetch optional historical event study from yfinance
        event_study = None
        try:
            event_study = get_earnings_event_study(ticker)
        except Exception as exc:
            logger.warning("event study unavailable for %s: %s", ticker, exc)

        return {
            "symbol": symbol.upper(),
            "setup_score": setup_score,
            "setup_score_note": "Uncalibrated heuristic score (0-100) from the listed factors. Not a probability; not validated against historical outcomes.",
            "verdict": verdict,
            "base_score": 50,
            "signals": factors,
            "metrics": {
                "ret_10d": sf(ret_10d),
                "vol_ratio": sf(vol_ratio),
                "news_sentiment": "positive" if news_score > 0 else ("negative" if news_score < 0 else "neutral"),
                "rec": rec.upper() if rec else None,
                "upside": upside,
            },
            "ai_analysis": ai_analysis,
            "headlines": news_articles[:4],
            "event_study": event_study,
            "source": f"{px_src} (prices)" + ("; analyst fields: dev provider" if info else "; analyst fields unavailable") + (" + LLM commentary" if ai_analysis else ""),
            "as_of": _now_iso(),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Earnings predictor error: {e!s}") from None

@router.get("/api/earnings/results/{symbol}", tags=["Earnings"])
async def earnings_results(symbol: str) -> dict[str, Any]:
    """The company's reported figures: up to five quarters and four full years, newest first."""
    symbol = validate_symbol(symbol)
    r = await asyncio.to_thread(get_market_data().statements, nse(symbol))
    # A provider can stop at a quarter from long ago; calling that "the latest quarter" would mislead.
    newest = r.quarters[0]["end"] if r.quarters else ""
    current = newest >= (datetime.now(timezone.utc) - timedelta(days=230)).strftime("%Y-%m")
    return {"symbol": symbol.upper().replace(".NS", "").replace(".BO", ""), "currency": r.currency, "unit": r.unit,
            "quarters": r.quarters[:5] if current else [], "years": r.years[:4], "source": r.source, "as_of": r.as_of}


@router.get("/api/earnings/event-study/{symbol}", tags=["Earnings"])
async def earnings_event_study_endpoint(symbol: str):
    symbol = validate_symbol(symbol)
    try:
        return get_earnings_event_study(symbol)
    except Exception as e:
        raise HTTPException(500, f"Error generating event study for {symbol}: {e!s}") from None

# ─── 7. Live Market Indices (Nifty 50, Sensex, Bank Nifty) ───────────────────

def _fetch_single_index(symbol: str) -> Optional[dict]:
    try:
        q = get_market_data().quote(symbol)
    except HTTPException as e:
        logger.warning("Index %s unavailable: %s", symbol, e.detail)
        return None
    return {"price": round(q.price, 2), "change_pct": q.change_pct, "source": q.source, "as_of": q.as_of}

async def get_indices_live() -> dict:
    indices = {"^NSEI": "nifty", "^BSESN": "sensex", "^NSEBANK": "banknifty"}
    sem = asyncio.Semaphore(3)

    async def _fetch_idx(sym: str, key: str):
        async with sem:
            res = await asyncio.to_thread(_fetch_single_index, sym)
            return key, res

    results = await asyncio.gather(*[_fetch_idx(sym, key) for sym, key in indices.items()])
    data = {}
    for key, res in results:
        data[key] = res if res else unavailable("market-data providers")

    if any(v.get("status") != "unavailable" for v in data.values()):
        set_cached("market_indices", data, ttl_seconds=60)
    return data

@router.get("/api/market/indices")
async def market_indices():
    cached = get_cached("market_indices")
    if cached:
        return cached
    return await get_indices_live()



# ─── Public: Nifty 50 daily closes for the landing page ─────────────────────────
# Fixed symbol and a fixed set of ranges, so this public route can't be used to pull arbitrary data.
NIFTY_RANGES = {"1mo": "1mo", "6mo": "6mo", "1y": "1y"}


@router.get("/api/market/nifty-history")
async def nifty_history(range: str = "1mo") -> dict[str, Any]:
    if range not in NIFTY_RANGES:
        raise HTTPException(422, detail=f"range must be one of {', '.join(NIFTY_RANGES)}")
    key = f"nifty_history_{range}"
    cached = get_cached(key)
    if cached:
        return cached
    try:
        df = await asyncio.to_thread(_ohlcv, "^NSEI", NIFTY_RANGES[range])
    except HTTPException as e:
        logger.warning("Nifty history unavailable: %s", e.detail)
        return {**unavailable("market-data providers", "no provider returned Nifty 50 history"), "range": range, "points": []}
    closes = df["close"].dropna()
    if len(closes) < 2:
        return {**unavailable(df.attrs.get("source", "market-data providers"), "not enough history"), "range": range, "points": []}
    last, prev = float(closes.iloc[-1]), float(closes.iloc[-2])
    first = float(closes.iloc[0])
    data = {
        "symbol": "NIFTY 50",
        "range": range,
        "points": [{"date": d, "close": round(float(v), 2)} for d, v in zip(pd.DatetimeIndex(closes.index).strftime("%Y-%m-%d"), closes, strict=True)],
        "last_close": round(last, 2),
        "day_change_pct": round((last / prev - 1) * 100, 2),
        "range_change_pct": round((last / first - 1) * 100, 2),
        "source": df.attrs.get("source"),
        "as_of": df.attrs.get("as_of"),
    }
    set_cached(key, data, ttl_seconds=900)
    return data
