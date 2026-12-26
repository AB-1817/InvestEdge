"""Mutual funds: search, category rankings, one fund in detail, and the funds a user holds.

Rankings order funds by past return and say so. They are arithmetic on AMFI's NAVs, not a recommendation.
"""
import asyncio
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator

from auth import AuthUser, current_user
from common import unavailable
from db.fund_repo import MAX_FUNDS, FundRepository
from funds import history, metrics
from funds.amfi import PERIODS, SOURCE, FundsUnavailable, Scheme, as_of_iso, directory, years_before

router = APIRouter(tags=["Mutual funds"])
Period = Literal["1y", "3y", "5y"]
RANGE_YEARS = {"1y": 1, "3y": 3, "5y": 5}


async def _schemes() -> Dict[int, Scheme]:
    try:
        return await asyncio.to_thread(directory.schemes)
    except FundsUnavailable as e:
        raise HTTPException(503, detail=unavailable(SOURCE, str(e))) from None


def _stamp() -> Dict[str, Any]:
    return {"source": SOURCE, "as_of": as_of_iso(directory.as_of)}


def _brief(s: Scheme) -> Dict[str, Any]:
    return {"code": s.code, "name": s.name, "house": s.house, "plan": s.plan, "option": s.option,
            "option_label": s.option_label, "category": s.category.name, "group": s.category.group,
            "nav": s.nav, "nav_date": s.nav_date.isoformat(), "returns": s.returns}


async def _one(code: int) -> Scheme:
    s = (await _schemes()).get(code)
    if s is None:
        raise HTTPException(404, detail="No active mutual fund scheme has this code.")
    return s


def _plan_gap(s: Scheme) -> Optional[Dict[str, Any]]:
    """Yearly return of the Direct plan minus the Regular plan of the same fund: what the distributor's share costs."""
    if s.option != "growth" or not s.plan:
        return None
    twins = [v for v in directory.variants(s) if v.option == "growth" and v.plan and v.plan != s.plan]
    if not twins:
        return None
    direct, regular = (s, twins[0]) if s.plan == "direct" else (twins[0], s)
    for p in ("5y", "3y", "1y"):
        if p in direct.returns and p in regular.returns:
            return {"period": p, "direct_code": direct.code, "regular_code": regular.code, "direct_pct": direct.returns[p],
                    "regular_pct": regular.returns[p], "gap": round(direct.returns[p] - regular.returns[p], 2)}
    return None


@router.get("/api/funds/categories")
async def fund_categories() -> Dict[str, Any]:
    await _schemes()
    return {"categories": directory.categories(), "schemes": len(await _schemes()), **_stamp()}


@router.get("/api/funds/search")
async def search_funds(q: str = Query(min_length=1, max_length=80), limit: int = Query(default=8, ge=1, le=20)) -> Dict[str, Any]:
    await _schemes()
    found = await asyncio.to_thread(directory.search, q, limit)
    return {"query": q, "results": [_brief(s) for s in found], **_stamp()}


@router.get("/api/funds/rankings")
async def fund_rankings(category: str = Query(max_length=80), plan: Literal["direct", "regular"] = "direct",
                        period: Period = "3y") -> Dict[str, Any]:
    await _schemes()
    known = next((c for c in directory.categories() if c["name"] == category), None)
    if known is None:
        raise HTTPException(404, detail="Unknown fund category.")
    head = {"category": known, "plan": plan, "period": period, **_stamp()}
    if not known["rankable"]:
        return {**head, "status": "not_ranked", "funds": [], "without_history": 0,
                "reason": "Funds here follow different indices, sectors or goals, so ranking them by return would compare unlike things."}
    if period in directory.missing_periods:
        raise HTTPException(503, detail=unavailable(SOURCE, f"NAVs from {PERIODS[period]} years ago could not be read"))
    ranked = await asyncio.to_thread(directory.ranked, category, plan, period)
    funds, place = [], 0
    for i, s in enumerate(ranked):
        if i == 0 or s.returns[period] != ranked[i - 1].returns[period]:
            place = i + 1                  # equal returns share a place
        funds.append({**_brief(s), "rank": place})
    names = {(s.house, s.name) for s in (await _schemes()).values()
             if s.category.name == category and s.plan == plan and s.option == "growth"}
    return {**head, "status": "ok", "funds": funds, "without_history": len(names) - len(ranked)}


@router.get("/api/funds/{code}")
async def fund_detail(code: int) -> Dict[str, Any]:
    s = await _one(code)
    change = round((s.nav / s.prev_nav - 1) * 100, 2) if s.prev_nav else None
    return {**_brief(s), "isin": s.isin, "rankable": s.category.rankable, "change_pct": change,
            "standing": {p: st for p in PERIODS if (st := directory.standing(s, p))},
            "plan_gap": _plan_gap(s), "variants": [_brief(v) for v in directory.variants(s)], **_stamp()}


@router.get("/api/funds/{code}/history")
async def fund_history(code: int, range: Literal["1y", "3y", "5y", "max"] = "3y") -> Dict[str, Any]:
    s = await _one(code)
    try:
        navs = await asyncio.to_thread(history.fetch, s)
    except FundsUnavailable as e:
        raise HTTPException(503, detail=unavailable(history.SOURCE, str(e))) from None
    if len(navs) < 2:
        raise HTTPException(503, detail=unavailable(history.SOURCE, "there is no NAV history for this scheme"))
    shown = navs if range == "max" else metrics.since(navs, years_before(navs[-1][0], RANGE_YEARS[range]))
    # For payout options the NAV drops by each payout, so these figures would understate what the holder received.
    counts = s.option != "idcw"
    return {
        "code": code, "range": range, "from": shown[0][0].isoformat(), "to": shown[-1][0].isoformat(), "first": navs[0][0].isoformat(),
        "series": [{"time": d.isoformat(), "nav": n} for d, n in metrics.thin(shown)],
        "payouts_excluded": not counts,
        "worst_fall": metrics.worst_fall(shown) if counts else None,
        "volatility_pct": metrics.volatility(shown) if counts else None,
        "rolling": metrics.rolling(navs, 3) if counts else None,
        "sip": [x for y in (1, 3, 5, 10) if (x := metrics.sip(navs, y))] if counts else [],
        "source": history.SOURCE, "as_of": navs[-1][0].isoformat(),
    }


# ── The user's own funds ────────────────────────────────────────────────────────

class SavedFundIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: int = Field(gt=0, lt=10_000_000)
    units: float = Field(gt=0, le=1_000_000_000, allow_inf_nan=False)
    avg_nav: float = Field(gt=0, le=10_000_000, allow_inf_nan=False)


class FundsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    funds: List[SavedFundIn] = Field(max_length=MAX_FUNDS)

    @field_validator("funds")
    @classmethod
    def _unique(cls, v: List[SavedFundIn]) -> List[SavedFundIn]:
        if len({f.code for f in v}) != len(v):
            raise ValueError("a scheme appears more than once; combine it into one line")
        return v


@router.put("/api/me/funds")
async def save_funds(body: FundsIn, user: AuthUser = Depends(current_user)) -> Dict[str, Any]:
    known = await _schemes()
    held = {f["code"] for f in await FundRepository.list(user.id)}
    # A scheme that closed after it was saved may stay; a new one has to exist.
    unknown = [f.code for f in body.funds if f.code not in known and f.code not in held]
    if unknown:
        raise HTTPException(422, detail=f"No active mutual fund scheme has code {unknown[0]}.")
    await FundRepository.replace(user.id, [f.model_dump() for f in body.funds])
    return {"funds": await FundRepository.list(user.id)}


def _mix(rows: List[Dict[str, Any]], key: str, total: float) -> List[Dict[str, Any]]:
    out: Dict[str, float] = {}
    for r in rows:
        out[r[key]] = out.get(r[key], 0) + r["value"]
    return [{"name": k, "pct": round(v / total * 100, 1)} for k, v in sorted(out.items(), key=lambda kv: -kv[1])]


@router.get("/api/me/funds")
async def my_funds(user: AuthUser = Depends(current_user)) -> Dict[str, Any]:
    """Saved funds valued at the latest NAV, how each stands in its category, and what the whole is made of."""
    saved = await FundRepository.list(user.id)
    if not saved:
        return {"status": "empty", "funds": []}
    known = await _schemes()
    rows: List[Dict[str, Any]] = []
    closed: List[Dict[str, Any]] = []
    for f in saved:
        s = known.get(f["code"])
        if s is None:
            closed.append(f)               # no current NAV: listed, never valued at zero
            continue
        value, invested = f["units"] * s.nav, f["units"] * f["avg_nav"]
        gap = _plan_gap(s)
        rows.append({**_brief(s), "units": f["units"], "avg_nav": f["avg_nav"], "value": round(value, 2),
                     "invested": round(invested, 2), "gain": round(value - invested, 2),
                     "gain_pct": round((value / invested - 1) * 100, 2),
                     "day_change": round(f["units"] * (s.nav - s.prev_nav), 2) if s.prev_nav else None,
                     "standing": next(({"period": p, **st} for p in ("5y", "3y", "1y") if (st := directory.standing(s, p))), None),
                     "plan_gap": gap if gap and s.plan == "regular" else None})
    total = sum(r["value"] for r in rows)
    invested = sum(r["invested"] for r in rows)
    for r in rows:
        r["weight_pct"] = round(r["value"] / total * 100, 1)
    dated = [r["day_change"] for r in rows if r["day_change"] is not None]
    return {
        "status": "ok", "funds": rows, "no_nav": closed,
        "summary": {"value": round(total, 2), "invested": round(invested, 2), "gain": round(total - invested, 2),
                    "gain_pct": round((total / invested - 1) * 100, 2) if invested else None,
                    "day_change": round(sum(dated), 2) if dated and len(dated) == len(rows) else None, "count": len(saved)},
        "mix": {"group": _mix(rows, "group", total), "category": _mix(rows, "category", total), "house": _mix(rows, "house", total)},
        **_stamp(),
    }
