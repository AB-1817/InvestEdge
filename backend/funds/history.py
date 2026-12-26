"""Daily NAV history for one scheme, from mfapi.in.

AMFI serves history 90 days at a time, so five years of one fund would take twenty large downloads. mfapi.in is an
unofficial service that republishes AMFI's NAVs per scheme. It is checked against AMFI before use: if its NAV for
AMFI's latest date differs, the history is refused rather than shown.
"""
import logging
from datetime import date, datetime
from typing import Any, List, Optional, Tuple

import httpx

from common import get_cached, set_cached
from funds.amfi import USER_AGENT, FundsUnavailable, Scheme

logger = logging.getLogger("investedge.funds")
URL = "https://api.mfapi.in/mf/{code}"
SOURCE = "AMFI NAVs via mfapi.in"
TTL = 6 * 3600


def parse(rows: List[Any]) -> List[Tuple[date, float]]:
    out: dict[date, float] = {}
    for r in rows:
        try:
            nav = float(r["nav"])
            if nav > 0:
                out[datetime.strptime(r["date"], "%d-%m-%Y").date()] = nav
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(out.items())


def after_unit_change(navs: List[Tuple[date, float]]) -> List[Tuple[date, float]]:
    """Drops everything before the last overnight jump too big to be a market move: the unit's value was changed
    there, and the two sides can't be compared."""
    start = 0
    for i in range(1, len(navs)):
        if not 0.6 < navs[i][1] / navs[i - 1][1] < 1.6:
            start = i
    return navs[start:]


def agrees(navs: List[Tuple[date, float]], s: Scheme) -> bool:
    same_day: Optional[float] = dict(navs).get(s.nav_date)
    if same_day is not None:
        return abs(same_day - s.nav) <= max(0.01, s.nav * 0.001)
    # It can lag a day or two; then the last NAVs must at least be close in both time and value.
    return bool(navs) and (s.nav_date - navs[-1][0]).days <= 10 and 0.7 < navs[-1][1] / s.nav < 1.4


def fetch(s: Scheme) -> List[Tuple[date, float]]:
    key = f"fund-history:{s.code}"
    hit: Optional[List[Tuple[date, float]]] = get_cached(key)
    if hit is not None:
        return hit
    try:
        r = httpx.get(URL.format(code=s.code), timeout=20, headers={"User-Agent": USER_AGENT})
        r.raise_for_status()
        navs = parse(r.json().get("data") or [])
    except (httpx.HTTPError, ValueError, AttributeError) as e:
        logger.warning("mfapi history failed for %s: %s", s.code, e.__class__.__name__)
        raise FundsUnavailable("the NAV history service did not answer") from None
    if not agrees(navs, s):
        logger.warning("mfapi history for %s disagrees with AMFI; not used", s.code)
        raise FundsUnavailable("the NAV history did not match AMFI's latest NAV")
    navs = after_unit_change(navs)
    set_cached(key, navs, TTL)
    return navs
