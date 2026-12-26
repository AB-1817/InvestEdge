"""Offer documents seen on SEBI's site and the facts read from them. Public information, shared by all users."""
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import case, or_, select, update

from db.models import IpoFiling
from db.session import session_scope
from ipos.sebi import Filing

FIELDS = ("company", "slug", "stage", "kind", "title", "url", "pdf_url", "filed_on")


def _row(r: IpoFiling) -> Dict[str, Any]:
    return {"sebi_id": r.sebi_id, **{f: getattr(r, f) for f in FIELDS}, "facts": r.facts, "facts_version": r.facts_version,
            "seen_at": r.seen_at if r.seen_at.tzinfo else r.seen_at.replace(tzinfo=timezone.utc)}


class IpoRepository:
    @staticmethod
    async def upsert(filings: List[Filing]) -> int:
        """Stores new filings and marks the rest as seen now. Returns how many were new."""
        now = datetime.now(timezone.utc)
        unique = {f.sebi_id: f for f in filings}
        async with session_scope() as s:
            known = {r.sebi_id: r for r in (await s.execute(select(IpoFiling).where(IpoFiling.sebi_id.in_(unique)))).scalars()}
            for sid, f in unique.items():
                row = known.get(sid)
                if row is None:
                    s.add(IpoFiling(sebi_id=sid, seen_at=now, facts_version=0, **{k: getattr(f, k) for k in FIELDS}))
                    continue
                if row.pdf_url != f.pdf_url:
                    row.facts_version = 0           # SEBI replaced the document: read it again
                for k in FIELDS:
                    setattr(row, k, getattr(f, k))
                row.seen_at = now
        return len(unique) - len(known)

    @staticmethod
    async def since(day: date) -> List[Dict[str, Any]]:
        async with session_scope() as s:
            rows = (await s.execute(select(IpoFiling).where(IpoFiling.filed_on >= day)
                                    .order_by(IpoFiling.filed_on.desc(), IpoFiling.sebi_id.desc()))).scalars().all()
        return [_row(r) for r in rows]

    @staticmethod
    async def company(slug: str) -> List[Dict[str, Any]]:
        async with session_scope() as s:
            rows = (await s.execute(select(IpoFiling).where(IpoFiling.slug == slug)
                                    .order_by(IpoFiling.filed_on.desc(), IpoFiling.sebi_id.desc()))).scalars().all()
        return [_row(r) for r in rows]

    @staticmethod
    async def unread(version: int, limit: int) -> List[Dict[str, Any]]:
        """Documents not yet read by this version of the parser; those with bid dates first."""
        async with session_scope() as s:
            rows = (await s.execute(select(IpoFiling)
                                    .where(IpoFiling.kind == "document", IpoFiling.pdf_url.is_not(None),
                                           or_(IpoFiling.facts_version < version, IpoFiling.facts_version.is_(None)))
                                    .order_by(case((IpoFiling.stage == "rhp", 0), else_=1), IpoFiling.filed_on.desc()).limit(limit))).scalars().all()
        return [_row(r) for r in rows]

    @staticmethod
    async def save_facts(sebi_id: int, facts: Optional[Dict[str, Any]], version: int) -> None:
        async with session_scope() as s:
            await s.execute(update(IpoFiling).where(IpoFiling.sebi_id == sebi_id).values(facts=facts, facts_version=version))
