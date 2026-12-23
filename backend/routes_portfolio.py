"""Saved portfolios and what is new for each holding: headlines naming the company and its NSE filings.

Holdings are personal data. They are stored per user, returned only to that user, and deleted on request.
"""
import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

import news_feeds
from auth import AuthUser, current_user
from common import _now_iso
from db.portfolio_repo import MAX_HOLDINGS, PortfolioRepository
from filings.feeds import FUNDS_AND_DEBT
from filings.feeds import SOURCE as FILINGS_SOURCE
from routers.news import _feed_source, fetch_news_feed
from routers.radar import filings_snapshot
from symbols import Symbol

router = APIRouter(prefix="/api/me/portfolio", tags=["Portfolio"])

PER_HOLDING = 3          # headlines and filings shown under each holding
NEWS_CONCURRENCY = 5


class SavedHoldingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    symbol: Symbol
    qty: int = Field(gt=0, le=10_000_000)
    avg_cost: float = Field(gt=0, le=10_000_000)

    @field_validator("symbol")
    @classmethod
    def _base(cls, v: str) -> str:
        return v.removesuffix(".NS")


class PortfolioIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    holdings: List[SavedHoldingIn] = Field(max_length=MAX_HOLDINGS)

    @field_validator("holdings")
    @classmethod
    def _unique(cls, v: List[SavedHoldingIn]) -> List[SavedHoldingIn]:
        seen: set[str] = set()
        for h in v:
            if h.symbol in seen:
                raise ValueError(f"{h.symbol} appears more than once; combine it into one line")
            seen.add(h.symbol)
        return v


def _parse_time(value: Any) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else None   # a time without a zone cannot be compared honestly


def _is_new(value: Any, last_seen: Optional[datetime]) -> bool:
    t = _parse_time(value)
    return bool(last_seen and t and t > last_seen)


@router.get("")
async def get_portfolio(user: AuthUser = Depends(current_user)) -> Dict[str, Any]:
    holdings = await PortfolioRepository.list(user.id)
    last_seen = await PortfolioRepository.last_seen(user.id)
    return {"holdings": holdings, "last_seen_at": last_seen.isoformat() if last_seen else None}


@router.put("")
async def save_portfolio(body: PortfolioIn, user: AuthUser = Depends(current_user)) -> Dict[str, Any]:
    await PortfolioRepository.replace(user.id, [h.model_dump() for h in body.holdings])
    return {"holdings": await PortfolioRepository.list(user.id)}


@router.delete("", status_code=204)
async def delete_portfolio(user: AuthUser = Depends(current_user)) -> None:
    await PortfolioRepository.clear(user.id)


@router.post("/seen")
async def mark_seen(user: AuthUser = Depends(current_user)) -> Dict[str, Any]:
    when = await PortfolioRepository.mark_seen(user.id)
    return {"last_seen_at": when.isoformat()}


@router.get("/updates")
async def portfolio_updates(user: AuthUser = Depends(current_user)) -> Dict[str, Any]:
    """Latest headlines naming each saved holding, and its latest NSE filings. Items published after the
    user's previous visit carry new: true. Nothing is filled in when a source has nothing for a stock."""
    holdings = await PortfolioRepository.list(user.id)
    last_seen = await PortfolioRepository.last_seen(user.id)
    symbols = [h["symbol"] for h in holdings]
    if not symbols:
        return {"holdings": [], "last_seen_at": last_seen.isoformat() if last_seen else None, "as_of": _now_iso()}

    filings: Dict[str, List[Dict[str, Any]]] = {s: [] for s in symbols}
    filings_status: Dict[str, Any] = {"status": "ok", "source": FILINGS_SOURCE}
    try:
        snap = await filings_snapshot()
        filings_status["as_of"] = snap["fetched_at"]
        for item in snap["items"]:
            sym = item.get("symbol")
            if sym in filings and item["category"] != FUNDS_AND_DEBT and len(filings[sym]) < PER_HOLDING:
                filings[sym].append({
                    "headline": item["headline"], "category": item["category"], "url": item.get("url"),
                    "published_at": item.get("published_at"), "new": _is_new(item.get("published_at"), last_seen),
                })
    except HTTPException:
        filings_status = {"status": "unavailable", "source": FILINGS_SOURCE, "as_of": _now_iso()}

    sem = asyncio.Semaphore(NEWS_CONCURRENCY)

    async def _news(sym: str) -> List[Dict[str, Any]]:
        async with sem:
            try:
                return await fetch_news_feed("", sym, PER_HOLDING)
            except Exception:
                return []

    news_lists = await asyncio.gather(*[_news(s) for s in symbols])
    all_news = [a for sub in news_lists for a in sub]

    out = []
    for sym, articles in zip(symbols, news_lists, strict=True):
        out.append({
            "symbol": sym,
            "news": [{"title": a["title"], "link": a.get("link"), "publisher": a.get("publisher"),
                      "time": a.get("time"), "new": _is_new(a.get("time"), last_seen)} for a in articles],
            "filings": filings[sym],
        })
    return {
        "holdings": out,
        "news_source": _feed_source(all_news) if all_news else news_feeds.SOURCE,
        "filings": filings_status,
        "last_seen_at": last_seen.isoformat() if last_seen else None,
        "as_of": datetime.now(timezone.utc).isoformat(),
    }
