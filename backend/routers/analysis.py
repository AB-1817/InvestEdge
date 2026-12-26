import asyncio
import logging
from datetime import datetime, timezone
from typing import List, Literal

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from common import _ohlcv, flatten_cols, nse, sf, unavailable
from data import get_market_data
from data.instruments import master
from indicators import _atr, _bbands, _ema, _macd, _rsi
from ledger_service import record_investedge_signal
from symbols import Symbol, validate_symbol

logger = logging.getLogger("investedge")
router = APIRouter()

# ─── 1. Chart Pattern Detection (Module 2) ────────────────────────────────────

class PatternReq(BaseModel):
    symbol: Symbol
    period: Literal["3mo", "6mo", "1y"] = "6mo"

@router.post("/api/patterns")
async def detect_patterns(req: PatternReq):
    ticker = nse(req.symbol)
    try:
        # Indicators need more history than the chart shows (EMA 200, 52-week range), so fetch two years
        # and slice the requested period for the chart and the period-specific figures.
        df = await asyncio.to_thread(_ohlcv, ticker, "2y")
        data_src, data_as_of = df.attrs["source"], df.attrs["as_of"]
        view_rows = {"3mo": 63, "6mo": 126, "1y": 252}[req.period]
        close = df["close"]
        high  = df["high"]
        low   = df["low"]
        vol   = df["volume"]

        df["ema20"]  = _ema(close, 20)
        df["ema50"]  = _ema(close, 50)
        df["ema200"] = _ema(close, 200)
        df["rsi"]    = _rsi(close, 14)
        df["macd"], df["macd_sig"], df["macd_hist"] = _macd(close)
        df["bb_upper"], df["bb_mid"], df["bb_lower"] = _bbands(close)
        df["atr"]    = _atr(high, low, close)
        df["vol_avg"] = vol.rolling(20).mean()

        signals = []
        n = len(df) - 1

        price_now = float(close.iloc[n])
        ema20     = float(df["ema20"].iloc[n])  if not np.isnan(df["ema20"].iloc[n]) else None
        ema50     = float(df["ema50"].iloc[n])  if not np.isnan(df["ema50"].iloc[n]) else None
        # An EMA over fewer than 200 sessions isn't a 200-day average; leave it out rather than mislabel it.
        ema200    = float(df["ema200"].iloc[n]) if n >= 199 and not np.isnan(df["ema200"].iloc[n]) else None
        rsi       = float(df["rsi"].iloc[n])    if not np.isnan(df["rsi"].iloc[n]) else None
        macd_h    = float(df["macd_hist"].iloc[n]) if not np.isnan(df["macd_hist"].iloc[n]) else None
        macd_hp   = float(df["macd_hist"].iloc[n-1]) if n > 0 and not np.isnan(df["macd_hist"].iloc[n-1]) else None
        bb_up     = float(df["bb_upper"].iloc[n]) if not np.isnan(df["bb_upper"].iloc[n]) else None
        bb_low    = float(df["bb_lower"].iloc[n]) if not np.isnan(df["bb_lower"].iloc[n]) else None
        atr       = float(df["atr"].iloc[n])    if not np.isnan(df["atr"].iloc[n]) else None
        cur_vol   = float(vol.iloc[n])
        avg_vol   = float(df["vol_avg"].iloc[n]) if not np.isnan(df["vol_avg"].iloc[n]) else None

        if ema20 and ema50 and ema200:
            if price_now > ema20 > ema50 > ema200:
                signals.append({
                    "type": "EMA Bullish Alignment",
                    "bias": "bullish",
                    "strength": "strong",
                    "desc": f"Price > EMA20 ({ema20:.1f}) > EMA50 ({ema50:.1f}) > EMA200 ({ema200:.1f})."
                })
            elif price_now < ema20 < ema50:
                signals.append({
                    "type": "EMA Bearish Alignment",
                    "bias": "bearish",
                    "strength": "strong",
                    "desc": f"Price < EMA20 ({ema20:.1f}) < EMA50 ({ema50:.1f})."
                })

        if rsi is not None:
            if rsi < 30:
                signals.append({
                    "type": "RSI Oversold",
                    "bias": "bullish",
                    "strength": "strong" if rsi < 25 else "medium",
                    "desc": f"RSI at {rsi:.1f}, below the 30 threshold."
                })
            elif rsi > 70:
                signals.append({
                    "type": "RSI Overbought",
                    "bias": "bearish",
                    "strength": "strong" if rsi > 75 else "medium",
                    "desc": f"RSI at {rsi:.1f}, above the 70 threshold."
                })
            elif 45 <= rsi <= 55:
                signals.append({
                    "type": "RSI Neutral",
                    "bias": "neutral",
                    "strength": "weak",
                    "desc": f"RSI at {rsi:.1f}, between 45 and 55."
                })

        if macd_h is not None and macd_hp is not None:
            if macd_hp < 0 and macd_h > 0:
                signals.append({
                    "type": "MACD Bullish Crossover",
                    "bias": "bullish",
                    "strength": "strong",
                    "desc": "The MACD line crossed above its signal line in the latest session."
                })
            elif macd_hp > 0 and macd_h < 0:
                signals.append({
                    "type": "MACD Bearish Crossover",
                    "bias": "bearish",
                    "strength": "strong",
                    "desc": "The MACD line crossed below its signal line in the latest session."
                })

        if bb_low and price_now <= bb_low * 1.01:
            signals.append({
                "type": "Bollinger Lower Band Touch",
                "bias": "bullish",
                "strength": "medium",
                "desc": f"Price is at or within 1% of the lower Bollinger Band ({bb_low:.1f})."
            })
        elif bb_up and price_now >= bb_up * 0.99:
            signals.append({
                "type": "Bollinger Upper Band Touch",
                "bias": "bearish",
                "strength": "medium",
                "desc": f"Price is at or within 1% of the upper Bollinger Band ({bb_up:.1f})."
            })

        if avg_vol and avg_vol > 0 and cur_vol > 2 * avg_vol:
            signals.append({
                "type": "Volume Surge",
                "bias": "bullish" if close.iloc[n] > close.iloc[n-1] else "bearish",
                "strength": "medium",
                "desc": f"Volume {cur_vol/avg_vol:.1f}x higher than 20-day average."
            })

        view = df.tail(view_rows)
        recent_low  = float(low.tail(60).min())
        recent_high = float(high.tail(60).max())
        supp = [round(recent_low, 2)]
        res  = [round(recent_high, 2)]
        if ema50:
            (supp if ema50 < price_now else res).append(round(ema50, 2))
        if ema200:
            (supp if ema200 < price_now else res).append(round(ema200, 2))

        bull_count = sum(1 for s in signals if s["bias"] == "bullish")
        bear_count = sum(1 for s in signals if s["bias"] == "bearish")
        bias = "bullish" if bull_count > bear_count else ("bearish" if bear_count > bull_count else "neutral")

        backtest_str: str | None = None
        oversold_pos = np.flatnonzero((view["rsi"] < 32).to_numpy())
        if len(oversold_pos) > 2:
            wins = 0
            total_ev = 0
            for pos in (int(p) for p in oversold_pos[:-1]):
                if pos + 15 < len(view):
                    entry_p = view["close"].iloc[pos]
                    exit_p  = view["close"].iloc[pos + 15]
                    if exit_p > entry_p:
                        wins += 1
                    total_ev += 1
            if total_ev > 0:
                wr = int((wins / total_ev) * 100)
                backtest_str = f"RSI oversold rule over the selected {req.period.replace('mo', ' months').replace('1y', '1 year')}: {wins}/{total_ev} trades profitable (+15 days). Win rate: {wr}%."

        if price_now and bias in ["bullish", "bearish"]:
            try:
                await record_investedge_signal(
                    symbol=req.symbol.upper().replace(".NS", "").replace(".BO", ""),
                    signal_type=signals[0]["type"] if signals else "Technical Setup",
                    strategy_name="Chart Pattern Detector",
                    signal_direction=bias,
                    signal_price=price_now,
                    snapshot={"rsi": sf(rsi), "ema50": sf(ema50), "bias": bias, "signals_count": len(signals)},
                )
            except Exception as e:
                logger.warning("Ledger write failed for pattern signal: %s", e)

        def num(v: object) -> float | None:
            return sf(v)

        chart_data = [
            {
                "time": day,
                "open": num(row["open"]), "high": num(row["high"]), "low": num(row["low"]), "close": num(row["close"]),
                "ema20": num(row["ema20"]), "ema50": num(row["ema50"]), "ema200": num(row["ema200"]) if i >= 199 else None,
                "volume": int(row["volume"]) if not np.isnan(row["volume"]) else 0,
            }
            for i, day, (_, row) in zip(range(len(df) - len(view), len(df)), pd.DatetimeIndex(view.index).strftime("%Y-%m-%d"),
                                        view.iterrows(), strict=True)
        ]
        prev_close = float(close.iloc[n - 1]) if n > 0 else None
        year = df.tail(252)
        has_year = len(df) >= 240  # about a year of sessions; otherwise no 52-week figures
        for sig in signals:  # the frontend's names, kept alongside the originals used by chat
            sig["direction"], sig["detail"] = sig["bias"], sig["desc"]

        return {
            "symbol": ticker,
            "display": req.symbol.upper().replace(".NS", "").replace(".BO", ""),
            "name": master.name_of(ticker),
            "period": req.period,
            "bias": bias,
            "bias_counts": {"bullish": bull_count, "bearish": bear_count},
            "price": {
                "current": sf(price_now),
                "open": num(df["open"].iloc[n]),
                "high": num(high.iloc[n]),
                "low": num(low.iloc[n]),
                "change_pct": round((price_now / prev_close - 1) * 100, 2) if prev_close else None,
                "rsi": sf(rsi),
                "ema20": sf(ema20),
                "ema50": sf(ema50),
                "ema200": sf(ema200),
                "atr": sf(atr),
                "52w_high": num(year["high"].max()) if has_year else None,
                "52w_low": num(year["low"].min()) if has_year else None,
            },
            "support": sorted(set(supp)),
            "resistance": sorted(set(res)),
            "signals": signals,
            "backtest": backtest_str,
            "chart_data": chart_data,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source": data_src,
            "as_of": data_as_of,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Error analyzing {ticker}: {e!s}") from None

# ─── 2. Fundamental Opportunity Scanner (Module 3) ───────────────────────────

def _pct(fraction: object) -> float | None:
    """A fraction as a percentage. Missing stays missing; a real zero stays zero."""
    return None if fraction is None else sf(float(str(fraction)) * 100)


class OppReq(BaseModel):
    symbol: Symbol

@router.post("/api/opportunity")
async def fundamental_analysis(req: OppReq):
    ticker = nse(req.symbol)
    try:
        fres = await asyncio.to_thread(get_market_data().fundamentals, ticker)
        info = fres.info

        cur_p        = sf(info.get("currentPrice") or info.get("regularMarketPrice"))
        target_mean  = sf(info.get("targetMeanPrice"))
        target_high  = sf(info.get("targetHighPrice"))
        target_low   = sf(info.get("targetLowPrice"))
        rec          = info.get("recommendationKey", "none")
        num_analysts = info.get("numberOfAnalystOpinions", 0)

        # An empty profile (what Yahoo returns when it throttles a server) is no data, not a neutral result.
        known = ("currentPrice", "regularMarketPrice", "trailingPE", "marketCap", "sector", "returnOnEquity")
        if not any(info.get(k) for k in known):
            raise HTTPException(503, detail=unavailable(
                fres.source, f"the data source returned an empty profile for {req.symbol.upper()}"))

        upside_pct = None
        if cur_p and target_mean and cur_p > 0:
            upside_pct = round(((target_mean - cur_p) / cur_p) * 100, 2)

        pe   = sf(info.get("trailingPE"))
        fpe  = sf(info.get("forwardPE"))
        roe  = _pct(info.get("returnOnEquity"))
        rev_g = _pct(info.get("revenueGrowth"))
        de   = sf(info.get("debtToEquity"))
        # Not dividendYield: Yahoo has sent that both as a fraction and as a percentage.
        div_y = _pct(info.get("trailingAnnualDividendYield"))
        mcap = info.get("marketCap")
        mcap_cr = f"₹{mcap / 1e7:,.0f} Cr" if mcap else None

        signals = []
        if upside_pct is not None:
            if upside_pct > 20:
                signals.append({
                    "category": "Analyst Target",
                    "sentiment": "positive",
                    "headline": f"Mean target is {upside_pct:.1f}% above the price",
                    "detail": f"Consensus target is ₹{target_mean:.1f} vs current price ₹{cur_p:.1f} ({num_analysts} analysts tracking)."
                })
            elif upside_pct < -10:
                signals.append({
                    "category": "Analyst Target",
                    "sentiment": "caution",
                    "headline": f"Mean target is {abs(upside_pct):.1f}% below the price",
                    "detail": f"Consensus target is ₹{target_mean:.1f} vs current price ₹{cur_p:.1f} ({num_analysts} analysts tracking)."
                })

        if rec in ("buy", "strong_buy"):
            signals.append({
                "category": "Analyst consensus",
                "sentiment": "positive",
                "headline": "Analysts' average rating is positive",
                "detail": f"The data source reports the average of {num_analysts} analyst ratings as '{rec.replace('_', ' ')}'. This is their view, not InvestEdge's."
            })

        if roe and roe > 18:
            signals.append({
                "category": "Quality Metric",
                "sentiment": "positive",
                "headline": f"Return on equity is {roe:.1f}%",
                "detail": "Above the 18% threshold used here."
            })

        if rev_g and rev_g > 15:
            signals.append({
                "category": "Growth Momentum",
                "sentiment": "positive",
                "headline": f"Revenue grew {rev_g:.1f}% year on year",
                "detail": "Above the 15% threshold used here."
            })

        if pe and pe > 65:
            signals.append({
                "category": "Valuation Watch",
                "sentiment": "caution",
                "headline": f"Trailing P/E is {pe:.1f}x",
                "detail": "Above the 65x threshold used here."
            })
        elif pe and pe < 15 and pe > 0:
            signals.append({
                "category": "Low earnings multiple",
                "sentiment": "positive",
                "headline": f"Trailing P/E is {pe:.1f}x",
                "detail": "Below the 15x threshold used here. A low multiple can also reflect expected problems."
            })

        if de and de > 150:
            signals.append({
                "category": "Leverage Risk",
                "sentiment": "caution",
                "headline": f"Debt is {de:.0f}% of equity",
                "detail": "Above the 150% threshold used here. Banks and lenders normally run higher."
            })

        return {
            "symbol": ticker,
            "display": req.symbol.upper(),
            "name": info.get("shortName") or info.get("longName") or ticker,
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "current_price": cur_p,
            "market_cap": mcap_cr,
            "analyst": {
                "recommendation": rec,
                "target_mean": target_mean,
                "target_high": target_high,
                "target_low": target_low,
                "upside_pct": upside_pct,
                "num_analysts": num_analysts,
            },
            "fundamentals": {
                "pe": pe,
                "forward_pe": fpe,
                "roe": f"{roe:.1f}%" if roe is not None else None,
                "revenue_growth": f"{rev_g:+.1f}%" if rev_g is not None else None,
                "debt_equity": f"{de:.1f}%" if de is not None else None,
                "dividend_yield": f"{div_y:.2f}%" if div_y is not None else None,
            },
            "signals": signals,
            "source": fres.source,
            "as_of": fres.as_of,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Error fetching fundamentals for {ticker}: {e!s}") from None

# ─── 3. Portfolio Multi-Holding Analyzer (Module 4) ───────────────────────────

class Holding(BaseModel):
    symbol: Symbol
    qty: int = Field(gt=0, le=10_000_000)
    avg_cost: float = Field(gt=0, le=10_000_000)

class PortfolioReq(BaseModel):
    holdings: List[Holding] = Field(min_length=1, max_length=50)

def _fetch_single_portfolio_holding(h: Holding) -> dict:
    ticker = nse(h.symbol)
    try:
        try:
            raw = _ohlcv(ticker, "3mo")
        except HTTPException:
            raw = pd.DataFrame()
        no_price = {
            "symbol": h.symbol, "qty": h.qty, "avg_cost": h.avg_cost,
            "current_price": None, "invested": round(h.qty * h.avg_cost, 2),
            "current_value": None, "pnl": None, "pnl_pct": None,
            "signal": None, "signal_reason": "No price available",
        }
        if raw.empty:
            return no_price

        df = flatten_cols(raw)
        close = df["close"]
        high  = df["high"]
        low   = df["low"]

        cur_p = sf(close.iloc[-1])
        if not cur_p:
            return no_price
        rsi_v = sf(_rsi(close, 14).iloc[-1])
        e20_v = sf(_ema(close, 20).iloc[-1])
        e50_v = sf(_ema(close, 50).iloc[-1])
        atr_v = sf(_atr(high, low, close).iloc[-1])

        invested = round(h.qty * h.avg_cost, 2)
        current  = round(h.qty * cur_p, 2)
        pnl      = round(current - invested, 2)
        pnl_pct  = round(pnl / invested * 100, 2) if invested else None

        signal, reason = "neutral", "No threshold crossed"
        if rsi_v:
            if rsi_v > 72:
                signal, reason = "overbought", f"RSI at {rsi_v:.0f}, above 72 (overbought reading)"
            elif rsi_v < 30:
                signal, reason = "oversold", f"RSI at {rsi_v:.0f}, below 30 (oversold reading)"

        if signal == "neutral" and cur_p and e50_v:
            if cur_p < e50_v * 0.93:
                signal, reason = "below_trend", f"Price {((e50_v - cur_p)/e50_v*100):.1f}% below EMA50"
            elif cur_p > e20_v * 1.0 if e20_v else False:
                signal, reason = "neutral", "Price above EMA20"

        return {
            "symbol": ticker.replace(".NS", "").replace(".BO", ""),
            "qty": h.qty,
            "avg_cost": h.avg_cost,
            "current_price": cur_p,
            "invested": invested,
            "current_value": current,
            "pnl": pnl,
            "pnl_pct": pnl_pct,
            "rsi": rsi_v,
            "ema20": e20_v,
            "ema50": e50_v,
            "atr": atr_v,
            "signal": signal,
            "signal_reason": reason,
            "weight_pct": None,
            "source": raw.attrs.get("source"),
            "as_of": raw.attrs.get("as_of"),
        }
    except Exception as e:
        return {"symbol": h.symbol, "error": str(e)}

@router.post("/api/portfolio")
async def analyze_portfolio(req: PortfolioReq):
    sem = asyncio.Semaphore(5)

    async def _fetch_with_sem(h: Holding):
        async with sem:
            return await asyncio.to_thread(_fetch_single_portfolio_holding, h)

    results = await asyncio.gather(*[_fetch_with_sem(h) for h in req.holdings])

    # Totals compare like with like: only holdings that have a price. The rest are listed, never valued at zero.
    priced = [r for r in results if r.get("current_value") is not None]
    unpriced = [r["symbol"] for r in results if r.get("current_value") is None]
    t_invested = round(sum(r["invested"] for r in priced), 2)
    t_current  = round(sum(r["current_value"] for r in priced), 2)
    t_pnl      = round(t_current - t_invested, 2)
    t_pnl_pct  = round((t_pnl / t_invested * 100) if t_invested else 0, 2)

    for r in results:
        if r.get("current_value") and t_current:
            r["weight_pct"] = round((r["current_value"] / t_current) * 100, 1)

    return {
        "holdings": results,
        "summary": {
            "total_invested": t_invested,
            "total_current": t_current,
            "total_pnl": t_pnl,
            "total_pnl_pct": t_pnl_pct,
            "count": len(results),
            "priced_count": len(priced),
            "unpriced": unpriced,
        },
        "source": ", ".join(sorted({r["source"] for r in priced if r.get("source")})) or "market data unavailable",
        "as_of": max((r["as_of"] for r in priced if r.get("as_of")), default=datetime.now(timezone.utc).isoformat()),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }




from orchestrator import get_contextual_advice, get_stock_explanation  # noqa: E402

# ─── 4. Innovation 1: Portfolio Doctor (Health Score + AI Advisor) ────────────

@router.post("/api/portfolio/doctor")
async def portfolio_doctor(req: PortfolioReq):
    try:
        data = await get_contextual_advice(req.holdings)
        return data
    except Exception as e:
        raise HTTPException(500, f"Portfolio Doctor error: {e!s}") from None

@router.get("/api/orchestrate/explain/{symbol}")
async def orchestrate_explain(symbol: str):
    try:
        data = await get_stock_explanation(validate_symbol(symbol))
        return data
    except Exception as e:
        raise HTTPException(500, f"Multi-Agent Orchestration error for {symbol}: {e!s}") from None

