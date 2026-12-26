"""Find a listed company by symbol or name, from the exchange instrument list."""
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Query

from common import unavailable
from data.instruments import master

router = APIRouter()


@router.get("/api/symbols/search")
async def search_symbols(q: str = Query(min_length=1, max_length=40), limit: int = Query(default=8, ge=1, le=20)) -> Dict[str, Any]:
    if not len(master):
        raise HTTPException(503, detail=unavailable(master.source, "the list of NSE companies has not loaded"))
    return {"query": q, "results": master.search(q, limit), "source": master.source, "as_of": master.loaded_at}
