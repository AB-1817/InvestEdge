"""IPOs from the offer documents companies file with SEBI. Facts and the company's own words; no ratings, no grey market."""
import asyncio
from typing import Any, Dict, Set

from fastapi import APIRouter, HTTPException, Path

from common import unavailable
from db.ipo_repo import IpoRepository
from ipos import service
from ipos.sebi import SOURCE, IposUnavailable

router = APIRouter(tags=["IPOs"])
_tasks: Set["asyncio.Task[Any]"] = set()


def _soon(work: Any) -> None:
    task = asyncio.create_task(work)
    _tasks.add(task)                      # the loop itself keeps only a weak reference
    task.add_done_callback(_tasks.discard)


@router.get("/api/ipos")
async def list_ipos() -> Dict[str, Any]:
    rows = await IpoRepository.since(service.oldest_shown())
    if not rows:
        try:
            await service.refresh()
        except IposUnavailable as e:
            raise HTTPException(503, detail=unavailable(SOURCE, str(e))) from None
        rows = await IpoRepository.since(service.oldest_shown())
    ipos = [{k: v for k, v in e.items() if k != "_source"} for e in service.companies(rows, service.today())]
    return {"ipos": ipos, "today": service.today().isoformat(), "source": SOURCE, "as_of": max(r["seen_at"] for r in rows).isoformat()}


@router.get("/api/ipos/{slug}")
async def ipo_detail(slug: str = Path(max_length=120, pattern=r"^[a-z0-9-]+$")) -> Dict[str, Any]:
    rows = await IpoRepository.company(slug)
    found = service.entry(rows, service.today()) if rows else None
    if found is None:
        raise HTTPException(404, detail="No offer document for this company has been seen on SEBI's site.")
    source = found.pop("_source")
    if found["reading"] == "pending":
        _soon(service.read_document(source))       # someone is waiting for this one, so it goes ahead of the queue
    return {
        **found, "facts": source["facts"],
        "read_from": {"title": source["title"], "url": source["pdf_url"] or source["url"], "stage": source["stage"], "filed_on": source["filed_on"].isoformat()},
        "filings": [{"title": r["title"], "stage": r["stage"], "kind": r["kind"], "url": r["url"], "short_url": r["pdf_url"], "filed_on": r["filed_on"].isoformat()} for r in rows],
        "today": service.today().isoformat(), "source": SOURCE, "as_of": max(r["seen_at"] for r in rows).isoformat(),
    }
