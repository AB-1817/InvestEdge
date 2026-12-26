"""Saved portfolios and what is new for each holding: headlines naming the company and its NSE filings.

Holdings are personal data. They are stored per user, returned only to that user, and deleted on request.
"""
import asyncio
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, List, Literal, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

import news_feeds
import portfolio_performance as perf
from auth import AuthUser, current_user
from common import _now_iso
from data import get_market_data
from data.base import DataUnavailable, SymbolNotFound
from db.portfolio_repo import MAX_HOLDINGS, PortfolioRepository
from filings.feeds import FUNDS_AND_DEBT
from filings.feeds import SOURCE as FILINGS_SOURCE
from routers.news import _feed_source, fetch_news_feed
from routers.radar import filings_snapshot
from symbols import Symbol

if TYPE_CHECKING:
    import pandas as pd

router = APIRouter(prefix="/api/me/portfolio", tags=["Portfolio"])

PER_HOLDING = 3          # headlines and filings shown under each holding
NEWS_CONCURRENCY = 5
PRICE_CONCURRENCY = 5
BENCHMARK = "^NSEI"
BASIS = "Your current holdings over this period"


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


async def _closes(ticker: str, period: str) -> Optional[Tuple["pd.Series[float]", str, str]]:
    try:
        r = await asyncio.to_thread(get_market_data().history, ticker, period)
    except (SymbolNotFound, DataUnavailable):
        return None
    if "close" not in r.frame.columns or r.frame.empty:
        return None
    return perf.daily(r.frame["close"]), r.source, r.as_of


@router.get("/performance")
async def portfolio_performance(range: Literal["1mo", "6mo", "1y"] = "6mo",
                                user: AuthUser = Depends(current_user)) -> Dict[str, Any]:
    """Today's change, the period against the Nifty 50, and concentration, for the saved holdings.

    Purchase dates are not stored, so the period describes the current holdings and is labelled that way."""
    holdings = await PortfolioRepository.list(user.id)
    if not holdings:
        return {"status": "empty", "range": range, "as_of": _now_iso()}
    qty = {h["symbol"]: int(h["qty"]) for h in holdings}
    sem = asyncio.Semaphore(PRICE_CONCURRENCY)

    async def _one(ticker: str) -> Optional[Tuple["pd.Series[float]", str, str]]:
        async with sem:
            return await _closes(ticker, range)

    *results, bench = await asyncio.gather(*[_one(f"{s}.NS") for s in qty], _one(BENCHMARK))
    found = {s: r for s, r in zip(qty, results, strict=True) if r is not None}
    if not found:
        return {"status": "unavailable", "source": "market data", "as_of": _now_iso()}
    closes = {s: r[0] for s, r in found.items()}
    return {
        "status": "ok", "range": range, "basis": BASIS,
        "day": perf.day_change(closes, qty),
        "period": perf.period(closes, qty, bench[0] if bench else None),
        "concentration": perf.concentration(closes, qty),
        "no_price": [s for s in qty if s not in found],
        "source": ", ".join(sorted({r[1] for r in found.values()})),
        "as_of": max(r[2] for r in found.values()),
    }


@router.get("/sectors")
async def portfolio_sectors(user: AuthUser = Depends(current_user)) -> Dict[str, Any]:
    """Sector of each saved holding, only where the data source names one. Kept apart from prices because
    company profiles are often blocked, and that must not delay or fail the rest of the page."""
    symbols = [h["symbol"] for h in await PortfolioRepository.list(user.id)]

    async def _sector(sym: str) -> Tuple[Optional[str], str, str]:
        r = await asyncio.to_thread(get_market_data().fundamentals, f"{sym}.NS")
        return r.info.get("sector") or None, r.source, r.as_of

    # Ask for one first. If profiles are blocked, forty-nine more failures would trip the provider's circuit
    # breaker and take prices down with them.
    got: Dict[str, Tuple[Optional[str], str, str]] = {}
    rest = list(symbols)
    while rest and not got:
        sym = rest.pop(0)
        try:
            got[sym] = await _sector(sym)
        except SymbolNotFound:
            continue
        except DataUnavailable:
            break
    if not got:
        return {"status": "unavailable", "source": "company profiles", "as_of": _now_iso()}
    sem = asyncio.Semaphore(PRICE_CONCURRENCY)

    async def _rest(sym: str) -> None:
        async with sem:
            try:
                got[sym] = await _sector(sym)
            except (SymbolNotFound, DataUnavailable):
                pass

    await asyncio.gather(*[_rest(s) for s in rest])
    known = {s: v[0] for s, v in got.items() if v[0]}
    if not known:
        return {"status": "unavailable", "source": "company profiles", "as_of": _now_iso()}
    return {"status": "ok", "sectors": known, "unknown": [s for s in symbols if s not in known],
            "source": ", ".join(sorted({v[1] for v in got.values()})), "as_of": max(v[2] for v in got.values())}
