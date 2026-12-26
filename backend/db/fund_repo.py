"""Mutual funds a user holds. Every query is scoped to the caller's user id."""
from datetime import datetime, timezone
from typing import Any, Dict, List

from sqlalchemy import delete, select

from db.models import SavedFund
from db.session import session_scope

MAX_FUNDS = 50


class FundRepository:
    @staticmethod
    async def list(user_id: str) -> List[Dict[str, Any]]:
        async with session_scope() as s:
            rows = (await s.execute(select(SavedFund).where(SavedFund.user_id == user_id)
                                    .order_by(SavedFund.position, SavedFund.id))).scalars().all()
        return [{"code": r.scheme_code, "units": r.units, "avg_nav": r.avg_nav} for r in rows]

    @staticmethod
    async def replace(user_id: str, funds: List[Dict[str, Any]]) -> None:
        """Make the saved funds exactly `funds` (already validated, unique schemes, in display order)."""
        if len(funds) > MAX_FUNDS:
            raise ValueError(f"at most {MAX_FUNDS} funds")
        now = datetime.now(timezone.utc)
        async with session_scope() as s:
            await s.execute(delete(SavedFund).where(SavedFund.user_id == user_id))
            for i, f in enumerate(funds):
                s.add(SavedFund(user_id=user_id, scheme_code=f["code"], units=f["units"], avg_nav=f["avg_nav"],
                                position=i, updated_at=now))
