"""Saved portfolios. Every query is scoped to the caller's user id; there is no way to read another user's rows."""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import delete, select

from db.models import PortfolioVisit, SavedHolding
from db.session import session_scope

MAX_HOLDINGS = 50


def _utc(t: datetime) -> datetime:
    """SQLite drops the timezone. Times are always written in UTC, so put it back before anything compares them."""
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


class PortfolioRepository:
    @staticmethod
    async def list(user_id: str) -> List[Dict[str, Any]]:
        async with session_scope() as s:
            rows = (await s.execute(select(SavedHolding).where(SavedHolding.user_id == user_id)
                                    .order_by(SavedHolding.position, SavedHolding.id))).scalars().all()
        return [{"symbol": r.symbol, "qty": r.qty, "avg_cost": r.avg_cost, "updated_at": _utc(r.updated_at).isoformat()}
                for r in rows]

    @staticmethod
    async def replace(user_id: str, holdings: List[Dict[str, Any]]) -> None:
        """Make the saved portfolio exactly `holdings` (already validated, unique symbols, in display order)."""
        if len(holdings) > MAX_HOLDINGS:
            raise ValueError(f"at most {MAX_HOLDINGS} holdings")
        now = datetime.now(timezone.utc)
        async with session_scope() as s:
            await s.execute(delete(SavedHolding).where(SavedHolding.user_id == user_id))
            for i, h in enumerate(holdings):
                s.add(SavedHolding(user_id=user_id, symbol=h["symbol"], qty=h["qty"], avg_cost=h["avg_cost"],
                                   position=i, updated_at=now))

    @staticmethod
    async def clear(user_id: str) -> None:
        async with session_scope() as s:
            await s.execute(delete(SavedHolding).where(SavedHolding.user_id == user_id))
            await s.execute(delete(PortfolioVisit).where(PortfolioVisit.user_id == user_id))

    @staticmethod
    async def last_seen(user_id: str) -> Optional[datetime]:
        async with session_scope() as s:
            visit = await s.get(PortfolioVisit, user_id)
            return _utc(visit.last_seen_at) if visit else None

    @staticmethod
    async def mark_seen(user_id: str, when: Optional[datetime] = None) -> datetime:
        when = when or datetime.now(timezone.utc)
        async with session_scope() as s:
            visit = await s.get(PortfolioVisit, user_id)
            if visit is None:
                s.add(PortfolioVisit(user_id=user_id, last_seen_at=when))
            else:
                visit.last_seen_at = when
        return when
