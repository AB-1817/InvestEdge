import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd
from fastapi import HTTPException

# ── Helper technical indicators & utilities ───────────────────────────────────

def _ema(series: pd.Series, length: int) -> pd.Series:
    return series.ewm(span=length, adjust=False).mean()

def _rsi(series: pd.Series, length: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(com=length - 1, adjust=False).mean()
    avg_loss = loss.ewm(com=length - 1, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def _atr(high: pd.Series, low: pd.Series, close: pd.Series, length=14) -> pd.Series:
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(com=length - 1, adjust=False).mean()

def _macd(series: pd.Series, fast=12, slow=26, signal=9):
    ema_fast = _ema(series, fast)
    ema_slow = _ema(series, slow)
    macd_line = ema_fast - ema_slow
    sig_line = _ema(macd_line, signal)
    histogram = macd_line - sig_line
    return macd_line, sig_line, histogram

def _bbands(series: pd.Series, length=20, std=2):
    mid = series.rolling(length).mean()
    sigma = series.rolling(length).std()
    return mid + std * sigma, mid, mid - std * sigma

def nse(symbol: str) -> str:
    s = symbol.upper().strip()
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


async def _headlines_for(symbols: list[str], per_symbol: int) -> list[dict[str, Any]]:
    """Recent headlines naming each symbol, tagged with it. The same feed the News and Portfolio screens use."""
    from routers.news import fetch_news_feed

    sem = asyncio.Semaphore(5)

    async def one(sym: str) -> list[dict[str, Any]]:
        async with sem:
            try:
                return [{**a, "symbol": sym} for a in await fetch_news_feed("", sym, per_symbol)]
            except Exception as exc:
                logging.getLogger("investedge").warning("headlines unavailable for %s: %s", sym, exc)
                return []

    return [a for sub in await asyncio.gather(*[one(s) for s in symbols]) for a in sub]


def _fetch_single_holding_diag(h) -> Optional[dict]:
    sym = h.symbol if hasattr(h, "symbol") else h.get("symbol")
    qty = h.qty if hasattr(h, "qty") else h.get("qty", 0)
    avg_cost = h.avg_cost if hasattr(h, "avg_cost") else h.get("avg_cost", 0)
    ticker = nse(sym)

    try:
        from data import get_market_data
        svc = get_market_data()
        try:
            info = svc.fundamentals(ticker).info
        except HTTPException:
            info = {}  # sector/beta/PE stay None: no licensed fundamentals source
        hist = svc.history(ticker, "3mo")
        close = hist.frame["close"]
        rsi_v = sf(_rsi(close, 14).iloc[-1])
        cur_p = sf(close.iloc[-1])
        if not cur_p:
            return None   # no price: never value a holding at zero; reported as unpriced by the caller
        sector = info.get("sector") or "Unknown"
        invested = qty * avg_cost
        current = qty * cur_p
        pnl = round(current - invested, 2)
        pnl_pct = sf(((current - invested) / invested) * 100) if invested else 0

        return {
            "symbol": sym.upper(),
            "sector": sector,
            "qty": qty,
            "avg_cost": avg_cost,
            "current_price": cur_p,
            "invested": round(invested, 2),
            "current": round(current, 2),
            "pnl": pnl,
            "pnl_pct": pnl_pct,
            "weight": 0,
            "rsi": rsi_v,
            "beta": sf(info.get("beta")),
            "pe": sf(info.get("trailingPE")),
            "source": hist.source,
            "as_of": hist.as_of,
        }
    except Exception:
        return None


# ─── Multi-Agent Portfolio Orchestration ──────────────────────────────────────

async def get_contextual_advice(portfolio_holdings: list) -> Dict[str, Any]:
    """
    Orchestrates:
    1. Market Regime Agent (macro trend, Nifty 50, volatility)
    2. Portfolio & Risk Diagnostics (P&L, sector weights, concentration, drawdowns)
    3. News RAG Agent (company-specific headlines)
    4. Synthesizes cross-referenced advice attributed to each agent.
    """
    from common import _groq_chat
    from routers.market import market_regime

    # 1. Fetch Market Regime concurrently with news & holding fundamentals
    regime_task = asyncio.create_task(market_regime())

    symbols = [h.symbol if hasattr(h, "symbol") else h.get("symbol") for h in portfolio_holdings]
    symbols = [s.upper().strip() for s in symbols if s]
    news_task = asyncio.create_task(_headlines_for(symbols, 3))

    # 2. Portfolio calculations & Health diagnostics concurrently with Semaphore(5)
    sem = asyncio.Semaphore(5)
    async def _fetch_holding_with_sem(h):
        async with sem:
            return await asyncio.to_thread(_fetch_single_holding_diag, h)

    diag_results = await asyncio.gather(*[_fetch_holding_with_sem(h) for h in portfolio_holdings])
    results = [r for r in diag_results if r is not None]
    unpriced = [s for s, r in zip(symbols, diag_results, strict=True) if r is None]

    sector_map: dict[str, float] = {}
    total_invested = 0.0
    total_current = 0.0

    for r in results:
        total_invested += r["invested"]
        total_current += r["current"]
        sec = r["sector"]
        sector_map[sec] = sector_map.get(sec, 0) + r["current"]

    # Compute weights
    for r in results:
        r["weight"] = round((r["current"] / total_current * 100) if total_current else 0, 1)

    # Health Scoring & Risk flags
    score = 100
    issues = []
    observations = []  # facts about the portfolio; never an instruction to trade
    risk_flags = []

    max_weight = max((r["weight"] for r in results), default=0)
    top_holding = next((r["symbol"] for r in results if r["weight"] == max_weight), "")
    if max_weight > 40:
        score -= 20
        issues.append(f"High concentration: {top_holding} is {max_weight:.0f}% of portfolio")
        observations.append(f"A 10% move in {top_holding} alone would move the portfolio by about {max_weight / 10:.1f}%")
        risk_flags.append({
            "flag": "Single-Stock Concentration",
            "agent": "Risk Agent",
            "severity": "high",
            "detail": f"{top_holding} accounts for {max_weight:.0f}% of portfolio capital.",
        })
    elif max_weight > 25:
        score -= 10
        issues.append(f"Moderate concentration: top holding {top_holding} is {max_weight:.0f}%")
        risk_flags.append({
            "flag": "Moderate Concentration",
            "agent": "Risk Agent",
            "severity": "medium",
            "detail": f"{top_holding} represents {max_weight:.0f}% of portfolio.",
        })

    top_sector = ""
    top_sector_pct = 0.0
    if sector_map and total_current > 0:
        top_sector = max(sector_map, key=lambda k: sector_map[k])
        top_sector_pct = round((sector_map[top_sector] / total_current * 100), 1)
        if top_sector_pct > 50:
            score -= 15
            issues.append(f"Sector overweight: {top_sector} is {top_sector_pct:.0f}% of portfolio")
            observations.append(f"{top_sector_pct:.0f}% of the value depends on one sector, {top_sector}")
            risk_flags.append({
                "flag": "Sector Overweight",
                "agent": "Risk Agent",
                "severity": "high",
                "detail": f"{top_sector} sector comprises {top_sector_pct:.0f}% of total portfolio value.",
            })

    overbought = [r["symbol"] for r in results if r["rsi"] and r["rsi"] > 70]
    if overbought:
        score -= 5 * len(overbought)
        issues.append(f"Overbought signals: {', '.join(overbought)} (RSI > 70)")
        observations.append(f"RSI(14) is above 70 for {', '.join(overbought)}, meaning recent gains have outpaced recent falls")
        risk_flags.append({
            "flag": "Overbought Holdings",
            "agent": "Chart Pattern Agent",
            "severity": "medium",
            "detail": f"{', '.join(overbought)} currently exhibiting technical overbought RSI > 70.",
        })

    big_losers = [r["symbol"] for r in results if r["pnl_pct"] and r["pnl_pct"] < -15]
    if big_losers:
        score -= 10
        issues.append(f"Significant drawdown: {', '.join(big_losers)} down >15%")
        observations.append(f"The latest price is more than 15% below your average cost for {', '.join(big_losers)}")
        risk_flags.append({
            "flag": "Deep Drawdown",
            "agent": "Portfolio Doctor",
            "severity": "high",
            "detail": f"{', '.join(big_losers)} experiencing >15% unrealized drawdown.",
        })

    if unpriced:
        issues.append(f"No price available for {', '.join(unpriced)}; left out of the score, weights and sectors")

    score = max(0, min(100, score))
    grade = "A" if score >= 85 else "B" if score >= 70 else "C" if score >= 55 else "D"

    pnl_total = round(total_current - total_invested, 2)
    pnl_pct_total = round((pnl_total / total_invested * 100) if total_invested else 0, 2)

    # Await regime & news tasks
    try:
        regime_data = await regime_task
    except Exception as exc:
        logging.getLogger("investedge").warning("market regime unavailable for portfolio advice: %s", exc)
        regime_data = {
            "status": "unavailable",
            "as_of": datetime.now(timezone.utc).isoformat(),
            "source": "InvestEdge regime classifier (Nifty 50 via market data layer)",
            "regime": None,
            "description": "Market regime data unavailable.",
        }

    try:
        news_items: list[dict[str, Any]] = await news_task
    except Exception:
        news_items = []

    # Map relevant news to symbols
    relevant_news = []
    for art in news_items:
        relevant_news.append({
            "symbol": art.get("symbol", ""),
            "title": art.get("title", ""),
            "publisher": art.get("publisher", ""),
        })

    # Regime risk correlation
    current_regime = regime_data.get("regime") or "Unavailable"
    if current_regime in ["Bear Phase", "High Volatility"] and top_sector_pct > 40:
        risk_flags.append({
            "flag": "Regime vs Allocation Conflict",
            "agent": "Market Regime Agent",
            "severity": "high",
            "detail": f"Market is in '{current_regime}' while portfolio is {top_sector_pct}% concentrated in {top_sector}.",
        })

    # 3. Groq Multi-Agent Synthesized Prompt
    holdings_summary = ", ".join(f"{r['symbol']} ({r['weight']}%, P&L {r['pnl_pct']:+.1f}%)" for r in results)
    sector_summary = ", ".join(f"{k}: {v/total_current*100:.0f}%" for k, v in sector_map.items()) if total_current else ""
    news_summary = "\n".join(f"- [{n['symbol']}] {n['title']}" for n in relevant_news[:6]) or "No high-impact headlines."

    groq_prompt = (
        f"You are the InvestEdge Orchestration Agent synthesizing insights from 4 specialized agents:\n\n"
        f"1. MARKET REGIME AGENT:\n"
        f"- Current Regime: {current_regime}\n"
        f"- Description: {regime_data.get('description', '')}\n\n"
        f"2. PORTFOLIO DOCTOR & RISK AGENT:\n"
        f"- Total P&L: {pnl_pct_total:+.1f}%\n"
        f"- Health Score: {score}/100 (Grade {grade})\n"
        f"- Holdings: {holdings_summary}\n"
        f"- Sector Allocation: {sector_summary}\n"
        f"- Identified Issues: {'; '.join(issues) if issues else 'None'}\n\n"
        f"3. NEWS RAG AGENT (Recent Headlines for Holdings):\n"
        f"{news_summary}\n\n"
        f"TASK:\n"
        f"Describe what these inputs show, in at most 180 words.\n"
        f"Cover concentration, sector mix, profit and loss, and any headline that names a holding.\n"
        f"Then list up to 3 questions the holder may want to research. Do not tell them to buy, sell, hold, trim, "
        f"add, hedge or rebalance, and do not predict prices.\n"
        f"Use only the numbers and headlines above. If something is missing, say so."
    )

    ai_advice = await _groq_chat(
        groq_prompt,
        system="You describe portfolio data on Indian stocks neutrally for research and education. Never give investment advice."
    )

    if not ai_advice:
        ai_advice = (
            f"Portfolio shows a health score of {score}/100 (Grade {grade}) with {pnl_pct_total:+.1f}% P&L. "
            f"Largest sector exposure: {top_sector or 'n/a'} ({top_sector_pct}%). "
            f"Market regime: {current_regime}. AI commentary unavailable; figures above are computed from market data."
        )

    # Structured Agent Insights
    agent_insights = {
        "regime_agent": {
            "agent": "Market Regime Agent",
            "regime": current_regime,
            "badge": f"from Regime Agent ({current_regime})",
            "insight": f"Market is in '{current_regime}'. {regime_data.get('description', '')}",
        },
        "news_agent": {
            "agent": "News RAG Agent",
            "badge": "from News Agent",
            "insight": f"Monitored {len(relevant_news)} recent headlines across your portfolio symbols.",
            "top_headline": relevant_news[0]["title"] if relevant_news else "No urgent news catalysts detected.",
        },
        "risk_agent": {
            "agent": "Risk Diagnostics Agent",
            "badge": "from Risk Agent",
            "insight": f"Top sector {top_sector or 'N/A'} holds {top_sector_pct}% of total capital; largest position is {max_weight:.0f}%.",
        },
        "portfolio_doctor": {
            "agent": "Portfolio Doctor",
            "badge": "from Portfolio Doctor",
            "insight": f"Assigned Health Grade {grade} ({score}/100) across {len(results)} holdings.",
        },
    }

    return {
        "score": score,
        "grade": grade,
        "holdings": results,
        "sector_allocation": {k: round(v / total_current * 100, 1) for k, v in sector_map.items()} if total_current else {},
        "summary": {
            "total_invested": round(total_invested, 2),
            "total_current": round(total_current, 2),
            "total_pnl": pnl_total,
            "total_pnl_pct": pnl_pct_total,
            "count": len(results),
        },
        "issues": issues,
        "unpriced": unpriced,
        "observations": observations,
        "regime": regime_data,
        "allocation_summary": f"{top_sector}: {top_sector_pct}% | Top Stock: {top_holding} ({max_weight:.0f}%)" if top_sector else "Balanced",
        "relevant_news": relevant_news[:8],
        "risk_flags": risk_flags,
        "agent_insights": agent_insights,
        "commentary": ai_advice,
        "source": ", ".join(sorted({r["source"] for r in results if r.get("source")})) or "market data unavailable",
        "as_of": max((r["as_of"] for r in results if r.get("as_of")), default=datetime.now(timezone.utc).isoformat()),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


# ─── Single Stock Multi-Agent Orchestration & Explanation ─────────────────────

async def get_stock_explanation(symbol: str) -> Dict[str, Any]:
    """
    Cross-references 4 specialized agents for a single stock:
    1. Chart Pattern Agent (Technicals, RSI, EMAs, MACD, BB, ATR, Backtest)
    2. Fundamental Agent (Valuation, ROE, Growth, Debt, Analyst Target)
    3. News Agent (Sentiment & Headline Catalysts)
    4. Market Regime Agent (Macro Nifty 50 alignment)

    Computes deterministic consensus & confidence in Python,
    then uses Groq purely to explain and narrate the cross-referenced rationale.
    """
    from common import _groq_chat
    from routers.analysis import OppReq, PatternReq, detect_patterns, fundamental_analysis
    from routers.market import market_regime

    clean_sym = symbol.upper().replace(".NS", "").replace(".BO", "").strip()
    ticker = nse(clean_sym)

    # Run all 4 agents concurrently
    patterns_task = asyncio.create_task(detect_patterns(PatternReq(symbol=clean_sym, period="6mo")))
    opp_task = asyncio.create_task(fundamental_analysis(OppReq(symbol=clean_sym)))
    regime_task = asyncio.create_task(market_regime())
    news_task = asyncio.create_task(_headlines_for([clean_sym], 8))

    chart_res, opp_res, regime_res, news_res = await asyncio.gather(
        patterns_task, opp_task, regime_task, news_task, return_exceptions=True
    )

    # 1. Parse Chart Pattern Agent Data
    chart_bias = "neutral"
    chart_signals = []
    chart_backtest = None
    rsi_val = None
    ema200_val = None
    cur_price = None

    if not isinstance(chart_res, Exception) and isinstance(chart_res, dict):
        chart_bias = chart_res.get("bias", "neutral")
        chart_signals = chart_res.get("signals", [])
        chart_backtest = chart_res.get("backtest")
        price_data = chart_res.get("price", {})
        rsi_val = price_data.get("rsi")
        ema200_val = price_data.get("ema200")
        cur_price = price_data.get("current")

    # 2. Parse Fundamental Agent Data
    fund_bias = "neutral"
    fund_signals = []
    pe_val = None
    roe_val = None
    upside_pct = None
    target_price = None
    rec_key = None

    if not isinstance(opp_res, Exception) and isinstance(opp_res, dict):
        fund_signals = opp_res.get("signals", [])
        pos_fund = sum(1 for s in fund_signals if s.get("sentiment") == "positive")
        caut_fund = sum(1 for s in fund_signals if s.get("sentiment") == "caution")
        fund_bias = "bullish" if pos_fund > caut_fund else ("bearish" if caut_fund > pos_fund else "neutral")

        funds = opp_res.get("fundamentals", {})
        pe_val = funds.get("pe")
        roe_val = funds.get("roe")

        analyst = opp_res.get("analyst", {})
        upside_pct = analyst.get("upside_pct")
        target_price = analyst.get("target_mean")
        rec_key = analyst.get("recommendation")
        if cur_price is None:
            cur_price = opp_res.get("current_price")

    # 3. Parse News Agent Data
    news_sentiment = "neutral"
    news_articles = []
    bull_count = 0
    bear_count = 0
    rag_citations = []

    use_vector_rag = os.getenv("USE_VECTOR_RAG", "false").lower() in ("true", "1", "yes")
    if use_vector_rag:
        try:
            from rag.retriever import Retriever
            retriever = Retriever()
            retrieved_chunks = retriever.retrieve(f"{clean_sym} corporate earnings news growth catalysts", k=5, symbol=clean_sym)
            if retrieved_chunks:
                rag_citations = retriever.format_citations(retrieved_chunks)
                news_articles = [{"title": c.text_snippet[:120], "publisher": c.source} for c in rag_citations]
        except Exception as exc:
            logging.getLogger("investedge").warning("RAG enrichment skipped: %s", exc)

    if not news_articles and not isinstance(news_res, Exception) and isinstance(news_res, list):
        news_articles = news_res

    bull_words = ["beat", "growth", "profit", "surge", "record", "outperform", "upgrade", "deal", "order", "rally"]
    bear_words = ["miss", "weak", "decline", "loss", "downgrade", "cut", "disappoint", "fall", "drop", "penalty"]
    for a in news_articles:
        t = a.get("title", "").lower()
        if any(w in t for w in bull_words):
            bull_count += 1
        if any(w in t for w in bear_words):
            bear_count += 1
    news_sentiment = "bullish" if bull_count > bear_count else ("bearish" if bear_count > bull_count else "neutral")

    # 4. Parse Market Regime Agent Data
    regime_name = "Unavailable"
    regime_bias = "neutral"
    regime_desc = "Market regime data unavailable."
    regime_color = "#6b7280"

    if not isinstance(regime_res, Exception) and isinstance(regime_res, dict) and regime_res.get("regime"):
        regime_name = regime_res["regime"]
        regime_desc = regime_res.get("description", "")
        regime_color = regime_res.get("color", "#6b7280")
        if regime_name == "Bull Run":
            regime_bias = "bullish"
        elif regime_name == "Bear Phase":
            regime_bias = "bearish"
        else:
            regime_bias = "neutral"

    # ── DETERMINISTIC CONSENSUS & CONFIDENCE ENGINE (Pure Python) ───────────────
    # Directional scores: Bullish = +1, Bearish = -1, Neutral = 0
    scores = {
        "chart": 1.0 if chart_bias == "bullish" else (-1.0 if chart_bias == "bearish" else 0.0),
        "fundamental": 1.0 if fund_bias == "bullish" else (-1.0 if fund_bias == "bearish" else 0.0),
        "news": 1.0 if news_sentiment == "bullish" else (-1.0 if news_sentiment == "bearish" else 0.0),
        "regime": 1.0 if regime_bias == "bullish" else (-1.0 if regime_bias == "bearish" else 0.0),
    }

    # Weighting adjustments based on quantified data
    # 1. Chart strong indicators bonus
    if rsi_val and (rsi_val < 30 or rsi_val > 70):
        scores["chart"] *= 1.2
    # 2. Fundamental upside magnitude bonus
    if upside_pct is not None:
        if upside_pct > 20:
            scores["fundamental"] += 0.5
        elif upside_pct < -10:
            scores["fundamental"] -= 0.5
    # 3. News consensus strength bonus
    if (bull_count >= 3 and bear_count == 0) or (bear_count >= 3 and bull_count == 0):
        scores["news"] *= 1.25

    total_score = sum(scores.values())

    # Count unanimous agreement across the 4 agents
    directional_votes = [
        1 if scores["chart"] > 0 else (-1 if scores["chart"] < 0 else 0),
        1 if scores["fundamental"] > 0 else (-1 if scores["fundamental"] < 0 else 0),
        1 if scores["news"] > 0 else (-1 if scores["news"] < 0 else 0),
        1 if scores["regime"] > 0 else (-1 if scores["regime"] < 0 else 0),
    ]
    bull_votes = sum(1 for v in directional_votes if v > 0)
    bear_votes = sum(1 for v in directional_votes if v < 0)
    dominant_votes = max(bull_votes, bear_votes)

    # Net indicator reading (rule-based, uncalibrated; not a recommendation)
    if total_score >= 1.2:
        net_signal = "Indicators mostly positive"
        signal_color = "#047857"
    elif total_score >= 0.4:
        net_signal = "Indicators leaning positive"
        signal_color = "#0284c7"
    elif total_score <= -1.2:
        net_signal = "Indicators mostly negative"
        signal_color = "#ea580c"
    elif total_score <= -0.4:
        net_signal = "Indicators leaning negative"
        signal_color = "#d97706"
    else:
        net_signal = "Indicators mixed"
        signal_color = "#6b7280"

    # Agent contribution summaries
    agent_contributions = {
        "chart_agent": {
            "agent": "Chart Pattern Agent",
            "bias": chart_bias,
            "badge": f"from Chart Agent ({chart_bias.upper()})",
            "highlight": (
                f"RSI {rsi_val or 'N/A'}, Price {'above' if cur_price and ema200_val and cur_price > ema200_val else 'near'} 200 EMA"
                if rsi_val else "Technicals analyzed"
            ),
            "signals_count": len(chart_signals),
            "top_signals": [s["type"] for s in chart_signals[:3]],
            "backtest": chart_backtest,
            "metrics": {"rsi": rsi_val, "ema200": ema200_val, "current": cur_price},
        },
        "fundamental_agent": {
            "agent": "Fundamental Agent",
            "bias": fund_bias,
            "badge": f"from Fundamental Agent ({fund_bias.upper()})",
            "highlight": (
                f"P/E {pe_val or 'N/A'}x, ROE {roe_val or 'N/A'}, Analyst Target ₹{target_price or 'N/A'} ({f'{upside_pct:+.1f}%' if upside_pct is not None else 'N/A'})"
            ),
            "recommendation": rec_key,
            "signals_count": len(fund_signals),
            "metrics": {"pe": pe_val, "roe": roe_val, "upside_pct": upside_pct, "target_price": target_price},
        },
        "news_agent": {
            "agent": "News RAG Agent",
            "sentiment": news_sentiment,
            "badge": f"from News Agent ({news_sentiment.upper()})",
            "highlight": f"{bull_count} bullish vs {bear_count} bearish headlines across {len(news_articles)} articles",
            "headlines": [a["title"] for a in news_articles[:4]],
            "citations": [c.model_dump() for c in rag_citations],
            "vector_rag_active": use_vector_rag,
        },
        "regime_agent": {
            "agent": "Market Regime Agent",
            "regime": regime_name,
            "badge": f"from Regime Agent ({regime_name})",
            "color": regime_color,
            "highlight": f"Nifty 50 in '{regime_name}' — {regime_desc}",
        },
    }

    # Deterministic Risk Factors
    risk_factors = []
    if rsi_val and rsi_val > 70:
        risk_factors.append(f"Chart Agent flags overbought RSI ({rsi_val:.1f}), above the 70 threshold.")
    elif rsi_val and rsi_val < 30:
        risk_factors.append(f"Chart Agent notes deeply oversold RSI ({rsi_val:.1f}).")
    if pe_val and pe_val > 50:
        risk_factors.append(f"Trailing P/E is {pe_val:.1f}x, above the 50x threshold used here.")
    if bear_count > bull_count:
        risk_factors.append(f"News Agent reports {bear_count} headlines with negative wording, more than with positive wording.")
    if regime_name in ["Bear Phase", "High Volatility"]:
        risk_factors.append(f"Market Regime is '{regime_name}', a label based on the Nifty 50's trend, RSI and daily range.")
    if not risk_factors:
        risk_factors.append("No immediate high-severity risk factors flagged across active agents.")

    # ── Groq Multi-Agent Narrative Explanation ─────────────────────────────────
    groq_prompt = (
        f"Explain the multi-agent analysis for Indian stock '{clean_sym}' on NSE.\n\n"
        f"DETERMINISTIC CONSENSUS COMPUTED:\n"
        f"- Net Signal: {net_signal}\n"
        f"- Agent agreement: {dominant_votes}/4 agents point the same direction\n"
        f"- Total Score: {total_score:+.2f}\n\n"
        f"AGENT CONTRIBUTIONS:\n"
        f"1. Chart Pattern Agent: Bias '{chart_bias}', RSI={rsi_val}, Signals={', '.join([s['type'] for s in chart_signals[:3]]) or 'None'}\n"
        f"2. Fundamental Agent: Bias '{fund_bias}', P/E={pe_val}x, ROE={roe_val}, Target Upside={upside_pct}%, Analysts' average rating (Yahoo Finance)={rec_key or 'not available'}\n"
        f"3. News Agent: Sentiment '{news_sentiment}', {bull_count} positive headlines vs {bear_count} negative\n"
        f"4. Market Regime Agent: Regime '{regime_name}', Nifty macro context\n\n"
        f"TASK:\n"
        f"Write a sharp 3-4 sentence cross-referenced synthesis explaining why the indicator reading is '{net_signal}'. Do not recommend buying, selling or holding.\n"
        f"Explicitly cite each agent's contribution (e.g. 'Chart Agent flags...', 'Fundamental Agent confirms...', 'News Agent observes...', 'Regime Agent provides context...').\n"
        f"Do not invent any numbers; use the exact metrics provided above."
    )

    ai_synthesis = await _groq_chat(
        groq_prompt,
        system="You explain cross-referenced indicator data on Indian stocks neutrally for research and education. Never give buy/sell advice."
    )

    return {
        "symbol": ticker,
        "display": clean_sym,
        "net_signal": net_signal,
        "signal_color": signal_color,
        "agreement": {
            "agents_agreeing": dominant_votes,
            "of": 4,
            "total_weighted_score": round(total_score, 2),
            "dominant_direction": "positive" if bull_votes > bear_votes else ("negative" if bear_votes > bull_votes else "neutral"),
        },
        "synthesis": ai_synthesis,
        "citations": [c.model_dump() for c in rag_citations],
        "vector_rag_active": use_vector_rag,
        "agent_contributions": agent_contributions,
        "risk_factors": risk_factors,
        "source": " + ".join([*(sorted({r["source"] for r in (chart_res, opp_res) if isinstance(r, dict) and r.get("source")})
                                or ["no market data"]), "rule-based indicators", *(["LLM commentary"] if ai_synthesis else [])]),
        "as_of": datetime.now(timezone.utc).isoformat(),
    }
