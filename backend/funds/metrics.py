"""Arithmetic on one fund's daily NAVs. Describes what happened; nothing here is a forecast."""
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from funds.amfi import years_before

Navs = List[Tuple[date, float]]        # oldest first
TRADING_DAYS = 252


def since(navs: Navs, start: date) -> Navs:
    return [n for n in navs if n[0] >= start]


def worst_fall(navs: Navs) -> Optional[Dict[str, Any]]:
    if len(navs) < 2:
        return None
    v = np.array([n for _, n in navs])
    drop = v / np.maximum.accumulate(v) - 1
    low = int(drop.argmin())
    if drop[low] >= 0:
        return None
    high = int(v[:low + 1].argmax())
    back = next((d.isoformat() for d, n in navs[low:] if n >= v[high]), None)
    return {"pct": round(float(drop[low]) * 100, 2), "from": navs[high][0].isoformat(), "to": navs[low][0].isoformat(),
            "recovered": back}


def volatility(navs: Navs) -> Optional[float]:
    if len(navs) < 120:
        return None
    v = np.array([n for _, n in navs])
    return round(float(np.std(v[1:] / v[:-1] - 1, ddof=1) * np.sqrt(TRADING_DAYS)) * 100, 1)


def rolling(navs: Navs, years: int) -> Optional[Dict[str, Any]]:
    """Yearly return of every holding period of `years`, one starting on each day. Shows how much the start date
    mattered. Needs at least a year of different start dates to mean anything."""
    dates = np.array([d.toordinal() for d, _ in navs])
    v = np.array([n for _, n in navs])
    span = round(365.25 * years)
    ends = np.searchsorted(dates, dates + span)
    ok = ends < len(dates)
    if ok.sum() < TRADING_DAYS:
        return None
    r = ((v[ends[ok]] / v[ok]) ** (1 / years) - 1) * 100
    return {"years": years, "periods": int(ok.sum()), "worst": round(float(r.min()), 2), "middle": round(float(np.median(r)), 2),
            "best": round(float(r.max()), 2), "loss_share": round(float((r < 0).mean()) * 100, 1)}


def _add_month(d: date, months: int, day: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    return date(d.year + y, m + 1, min(day, 28))


def xirr(flows: List[Tuple[date, float]]) -> Optional[float]:
    """Yearly return that makes dated payments (negative) and the final value (positive) balance."""
    t0 = flows[0][0]

    def npv(rate: float) -> float:
        return float(sum(a / (1 + rate) ** ((d - t0).days / 365.25) for d, a in flows))

    lo, hi = -0.99, 10.0
    if npv(lo) * npv(hi) > 0:
        return None
    for _ in range(100):
        mid = (lo + hi) / 2
        if npv(lo) * npv(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return round((lo + hi) / 2 * 100, 2)


def sip(navs: Navs, years: int, monthly: int = 10_000) -> Optional[Dict[str, Any]]:
    """`monthly` rupees on the same day each month for `years`, at the first NAV on or after that day.
    Before exit load, stamp duty and tax."""
    if not navs:
        return None
    end = navs[-1][0]
    start = years_before(end, years)
    if navs[0][0] > start:
        return None
    units, flows, i = 0.0, [], 0
    for k in range(years * 12):
        due = _add_month(start, k, start.day)
        while i < len(navs) and navs[i][0] < due:
            i += 1
        if i == len(navs):
            break
        units += monthly / navs[i][1]
        flows.append((navs[i][0], -float(monthly)))
    value = units * navs[-1][1]
    return {"years": years, "monthly": monthly, "invested": monthly * len(flows), "value": round(value),
            "yearly_pct": xirr([*flows, (end, value)])}


def thin(navs: Navs, most: int = 400) -> Navs:
    """Evenly spaced points for drawing; the first and last are always kept."""
    if len(navs) <= most:
        return navs
    return [navs[i] for i in np.unique(np.linspace(0, len(navs) - 1, most).astype(int))]
