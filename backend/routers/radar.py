"""Opportunity Radar: what companies have just told the exchange, without scores or recommendations."""
from collections import Counter
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query

from common import get_cached, set_cached, unavailable
from data.instruments import master
from filings.feeds import CATEGORIES, FUNDS_AND_DEBT, SOURCE, failure_summary, load_filings
from symbols import validate_symbol

router = APIRouter()

CACHE_KEY = "radar_filings"
CACHE_SECONDS = 300  # NSE's feeds declare a 5-minute ttl
NOTE = ("Events are filings the companies made to NSE. The category describes the type of filing only. "
        "It is not a view on the stock and not investment advice.")


async def filings_snapshot() -> Dict[str, Any]:
    """Recent NSE filings, cached for the feeds' ttl. Raises 503 (unavailable shape) when none could be read."""
    data: Optional[Dict[str, Any]] = get_cached(CACHE_KEY)
    if data is None:
        data = await load_filings(master.name_index())
        if not data["items"]:
            why = failure_summary(data["feeds"])
            raise HTTPException(503, detail=unavailable(
                SOURCE, "no filings could be retrieved from NSE" + (f" ({why})" if why else "")))
        set_cached(CACHE_KEY, data, ttl_seconds=CACHE_SECONDS)
    return data


@router.get("/api/radar/filings")
async def radar_filings(
    symbol: Optional[str] = Query(default=None, max_length=20),
    category: Optional[str] = Query(default=None, max_length=40),
    q: Optional[str] = Query(default=None, max_length=80),
    limit: int = Query(default=60, ge=1, le=200),
    include_funds: bool = Query(default=False),
) -> Dict[str, Any]:
    sym = validate_symbol(symbol).replace(".NS", "").replace(".BO", "") if symbol else None
    if category and category not in CATEGORIES:
        raise HTTPException(400, detail=f"Unknown category. Use one of: {', '.join(CATEGORIES)}")

    data = await filings_snapshot()
    items = data["items"]
    hidden = 0
    if not include_funds and category != FUNDS_AND_DEBT:
        hidden = sum(1 for i in items if i["category"] == FUNDS_AND_DEBT)
        items = [i for i in items if i["category"] != FUNDS_AND_DEBT]
    if sym:
        items = [i for i in items if i.get("symbol") == sym]
    if category:
        items = [i for i in items if i["category"] == category]
    if q:
        needle = q.lower()
        items = [i for i in items if needle in i["company"].lower() or needle in i["headline"].lower()]

    companies = Counter(i["company"] for i in items)
    return {
        "status": "ok",
        "items": items[:limit],
        "total": len(items),
        "hidden_fund_notices": hidden,
        "categories": dict(Counter(i["category"] for i in items)),
        "active_companies": [{"company": c, "filings": n} for c, n in companies.most_common(8)],
        "feeds": data["feeds"],
        "all_categories": CATEGORIES,
        "note": NOTE,
        "source": SOURCE,
        "as_of": data["fetched_at"],
    }
