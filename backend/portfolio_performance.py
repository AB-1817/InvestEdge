"""Arithmetic over a set of holdings and their daily closes. No AI, no network, no advice.

Purchase dates are not stored, so nothing here is the user's actual return: the series answers "what would the
current holdings, in their current quantities, have been worth on each day of this period".
"""
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

TRADING_DAYS = 252
MIN_RETURNS_FOR_VOLATILITY = 15
START_TOLERANCE = pd.Timedelta(days=7)   # a holding may start this much later than the period and still count


def daily(close: "pd.Series[float]") -> "pd.Series[float]":
    """Closes keyed by plain date, so series from different sources line up."""
    s = close.dropna().astype(float)
    idx = pd.DatetimeIndex(s.index)
    if idx.tz is not None:
        idx = idx.tz_convert("Asia/Kolkata").tz_localize(None)
    s.index = idx.normalize()
    return s[~s.index.duplicated(keep="last")].sort_index()


def _pct(now: float, before: float) -> Optional[float]:
    return round((now / before - 1) * 100, 2) if before else None


def _iso(ts: Any) -> str:
    return str(pd.Timestamp(ts).date())


def day_change(closes: Dict[str, "pd.Series[float]"], qty: Dict[str, int]) -> Optional[Dict[str, Any]]:
    """Change from the previous close to the latest one. A holding whose latest price is from an earlier session
    than the others is left out and named: adding it would mix two different days."""
    usable = {s: c for s, c in closes.items() if len(c) >= 2}
    if not usable:
        return None
    session = max(c.index[-1] for c in usable.values())
    current = {s: c for s, c in usable.items() if c.index[-1] == session}
    rows = [{"symbol": s, "change": round(qty[s] * float(c.iloc[-1] - c.iloc[-2]), 2),
             "change_pct": _pct(float(c.iloc[-1]), float(c.iloc[-2]))} for s, c in current.items()]
    before = sum(qty[s] * float(c.iloc[-2]) for s, c in current.items())
    change = sum(qty[s] * float(c.iloc[-1] - c.iloc[-2]) for s, c in current.items())
    return {"session": _iso(session), "change": round(change, 2), "change_pct": _pct(before + change, before),
            "holdings": sorted(rows, key=lambda r: r["change"], reverse=True),
            "left_out": sorted(set(closes) - set(current))}


def worst_fall(value: "pd.Series[float]") -> Optional[Dict[str, Any]]:
    """Largest drop from a high to a later low, with both dates. None when the value never fell."""
    v = value.to_numpy(dtype=float)
    drop = v / np.maximum.accumulate(v) - 1
    low = int(drop.argmin())
    if drop[low] >= 0:
        return None
    high = int(v[:low + 1].argmax())
    return {"pct": round(float(drop[low]) * 100, 2), "from": _iso(value.index[high]), "to": _iso(value.index[low])}


def period(closes: Dict[str, "pd.Series[float]"], qty: Dict[str, int],
           benchmark: Optional["pd.Series[float]"]) -> Optional[Dict[str, Any]]:
    present = {s: c for s, c in closes.items() if len(c) >= 2}
    if not present:
        return None
    starts = [c.index[0] for c in present.values()]
    if benchmark is not None and len(benchmark):
        starts.append(benchmark.index[0])
    start = min(starts)
    full = {s: c for s, c in present.items() if c.index[0] <= start + START_TOLERANCE}
    left_out = sorted(set(closes) - set(full))
    if not full:
        return None
    prices = pd.DataFrame(full).sort_index().ffill().dropna()
    if len(prices) < 2:
        return None
    value = prices.mul(pd.Series({s: qty[s] for s in full})).sum(axis=1)
    index: Optional[pd.Series[float]] = None
    if benchmark is not None and len(benchmark):
        aligned = benchmark.reindex(benchmark.index.union(value.index)).ffill().reindex(value.index)
        # Only comparable when the index was trading by the first day and its data runs to the end of the period.
        if aligned.notna().all() and benchmark.index[-1] >= value.index[-1] - START_TOLERANCE:
            index = aligned / aligned.iloc[0] * 100
    rebased = value / value.iloc[0] * 100
    returns = value.pct_change().dropna()
    first, last = prices.iloc[0], prices.iloc[-1]
    movers = [{"symbol": s, "change": round(qty[s] * float(last[s] - first[s]), 2),
               "change_pct": _pct(float(last[s]), float(first[s]))} for s in full]
    return {
        "from": _iso(value.index[0]), "to": _iso(value.index[-1]),
        "change": round(float(value.iloc[-1] - value.iloc[0]), 2),
        "change_pct": _pct(float(value.iloc[-1]), float(value.iloc[0])),
        "benchmark_change_pct": None if index is None else round(float(index.iloc[-1]) - 100, 2),
        "holdings": sorted(movers, key=lambda r: r["change"], reverse=True),
        "left_out": left_out,
        "series": [{"time": _iso(t), "portfolio": round(float(v), 2),
                    "benchmark": None if index is None else round(float(index.loc[t]), 2)} for t, v in rebased.items()],
        "volatility_pct": (round(float(returns.std() * np.sqrt(TRADING_DAYS)) * 100, 1)
                           if len(returns) >= MIN_RETURNS_FOR_VOLATILITY else None),
        "worst_fall": worst_fall(value),
    }


def concentration(closes: Dict[str, "pd.Series[float]"], qty: Dict[str, int]) -> Optional[Dict[str, Any]]:
    values = {s: qty[s] * float(c.iloc[-1]) for s, c in closes.items() if len(c)}
    total = sum(values.values())
    if not total:
        return None
    ranked: List[tuple[str, float]] = sorted(values.items(), key=lambda kv: kv[1], reverse=True)
    return {"largest": {"symbol": ranked[0][0], "pct": round(ranked[0][1] / total * 100, 1)},
            "top3_pct": round(sum(v for _, v in ranked[:3]) / total * 100, 1), "count": len(ranked)}
