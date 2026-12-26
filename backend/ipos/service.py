"""Keeps the stored offer documents current and turns them into one entry per company."""
import asyncio
import logging
import time
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from config import get_settings
from db.ipo_repo import IpoRepository
from filings.feeds import IST
from ipos import prospectus, sebi

logger = logging.getLogger("investedge.ipos")
logging.getLogger("pypdf").setLevel(logging.ERROR)      # it reports every oddity in a PDF, hundreds per file
REFRESH_SECONDS = 3 * 3600
RETRY_SECONDS = 600
KEEP_DAYS = 550                  # SEBI's clearance for a draft lapses after 12 to 18 months
_locks: Dict[str, asyncio.Lock] = {}
_failed: Dict[int, float] = {}   # document -> when reading it last failed
_checked = 0.0


def _lock(name: str) -> asyncio.Lock:
    return _locks.setdefault(name, asyncio.Lock())


def today() -> date:
    return datetime.now(IST).date()


async def refresh() -> None:
    """Reads SEBI's three lists. One list failing doesn't lose the others; all three failing is an error."""
    global _checked
    if not get_settings().sebi_ipos:
        raise sebi.IposUnavailable("IPO filings are switched off")
    async with _lock("refresh"):
        results = await asyncio.gather(*(asyncio.to_thread(sebi.fetch_list, s) for s in sebi.LISTS), return_exceptions=True)
        good = [r for r in results if isinstance(r, list)]
        for stage, r in zip(sebi.LISTS, results, strict=True):
            if isinstance(r, BaseException):
                logger.warning("SEBI %s list failed: %s", stage, r)
        if not good:
            raise sebi.IposUnavailable("SEBI's filing lists did not answer")
        new = await IpoRepository.upsert([f for r in good for f in r])
        _checked = time.monotonic()
        logger.info("SEBI lists read, %d new filings", new)


async def read_document(row: Dict[str, Any]) -> bool:
    """Reads one abridged prospectus and stores its facts. False when it could not be downloaded; it is tried again later."""
    sid = row["sebi_id"]
    if time.monotonic() - _failed.get(sid, -1e9) < RETRY_SECONDS:
        return False
    async with _lock("read"):        # one at a time: a PDF takes memory and SEBI shouldn't be hurried
        try:
            data = await asyncio.to_thread(sebi.fetch_pdf, row["pdf_url"])
        except sebi.IposUnavailable as e:
            logger.warning("SEBI document %s not read: %s", sid, e)
            _failed[sid] = time.monotonic()
            return False
        try:
            text = await asyncio.to_thread(prospectus.read_text, data)
            facts: Optional[Dict[str, Any]] = await asyncio.to_thread(prospectus.parse, text)
            if facts is not None and not facts["sections"]:
                facts = None         # a scan, or fonts without text
        except Exception as e:       # a damaged or unusual PDF is a document we can't read, not an outage
            logger.warning("SEBI document %s unreadable: %s", sid, e.__class__.__name__)
            facts = None
        await IpoRepository.save_facts(sid, facts, prospectus.VERSION)
        return True


async def keep_current() -> None:
    """Background loop: refresh the lists, then read documents nobody has read yet."""
    while True:
        try:
            await refresh()
            for row in await IpoRepository.unread(prospectus.VERSION, 60):
                await read_document(row)
                await asyncio.sleep(2)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning("IPO refresh failed: %s", e)
        await asyncio.sleep(REFRESH_SECONDS if _checked else RETRY_SECONDS)


def phase(documents: List[Dict[str, Any]], day: date) -> str:
    """draft, dates_unknown, upcoming, open or closed, from the newest document and its bid dates."""
    newest = documents[0]
    if newest["stage"] == "draft":
        return "draft"
    dates = next((d["facts"]["dates"] for d in documents if d["stage"] == "rhp" and d["facts"] and d["facts"]["dates"]), None)
    if dates:
        return "upcoming" if day.isoformat() < dates["opens"] else "open" if day.isoformat() <= dates["closes"] else "closed"
    # The final prospectus is filed after bidding ends.
    return "closed" if newest["stage"] == "prospectus" or (day - newest["filed_on"]).days > 21 else "dates_unknown"


def reading(row: Dict[str, Any]) -> str:
    """none (no short document), pending, failed, unreadable or read."""
    if not row["pdf_url"]:
        return "none"
    if (row["facts_version"] or 0) < prospectus.VERSION:
        return "failed" if time.monotonic() - _failed.get(row["sebi_id"], -1e9) < RETRY_SECONDS else "pending"
    return "read" if row["facts"] else "unreadable"


def entry(filings: List[Dict[str, Any]], day: date) -> Optional[Dict[str, Any]]:
    """One company from its filings, newest first."""
    documents = [f for f in filings if f["kind"] == "document"]
    if not documents:
        return None
    newest = documents[0]
    # Final prospectuses have no short version, so the facts come from the newest document that does.
    source = next((d for d in documents if d["facts"]), None) or next((d for d in documents if d["pdf_url"]), newest)
    facts = source["facts"] or {}
    dates = facts.get("dates") or {}
    changed = [f for f in filings if f["kind"] == "update" and f["filed_on"] >= source["filed_on"]]
    return {"slug": newest["slug"], "company": newest["company"], "phase": phase(documents, day), "stage": newest["stage"],
            "filed_on": newest["filed_on"].isoformat(), "opens": dates.get("opens"), "closes": dates.get("closes"),
            "size": facts.get("size") or None, "reading": reading(source), "updates": len(changed), "_source": source}


def companies(rows: List[Dict[str, Any]], day: date) -> List[Dict[str, Any]]:
    by_slug: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        by_slug.setdefault(r["slug"], []).append(r)
    return [e for e in (entry(v, day) for v in by_slug.values()) if e]


def oldest_shown() -> date:
    return today() - timedelta(days=KEEP_DAYS)


