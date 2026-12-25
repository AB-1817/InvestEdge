"""NSE corporate-filing RSS feeds -> neutral events for the Opportunity Radar.

What this does and does not do:
- Items are what the company told the exchange. Categories describe the *kind* of filing; they carry no
  score, no sentiment and no buy/sell label.
- Each item keeps its source feed, publication time and a link to the exchange's own document.
- A feed that fails is reported in `feeds`; if every feed fails the caller gets an "unavailable" answer.
- The feeds carry company names, not tickers. A ticker is attached only when the name matches the NSE
  instrument master exactly after normalisation; otherwise `symbol` is None rather than guessed.
"""
import asyncio
import hashlib
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from defusedxml import ElementTree as ET

logger = logging.getLogger("investedge.filings")

BASE = "https://nsearchives.nseindia.com/content/RSS/"
SOURCE = "NSE corporate filings (RSS)"
USER_AGENT = "InvestEdge-research/1.0"
MAX_FEED_BYTES = 5_000_000
IST = timezone(timedelta(hours=5, minutes=30))


@dataclass(frozen=True)
class Feed:
    key: str
    url: str
    label: str


FEEDS = [
    Feed("announcements", BASE + "Online_announcements.xml", "Announcements"),
    Feed("results", BASE + "Financial_Results.xml", "Financial results"),
    Feed("board_meetings", BASE + "Board_Meetings.xml", "Board meetings"),
    Feed("insider_trading", BASE + "Insider_Trading.xml", "Insider trading disclosures"),
    Feed("shareholding", BASE + "Shareholding_Pattern.xml", "Shareholding patterns"),
]

FUNDS_AND_DEBT = "Fund NAV / debt notices"

# Order matters: the first match wins. Descriptive labels only. Whole-word matching, so "rating" does not
# match "operating". NSE's own SUBJECT field is part of the text searched.
ANNOUNCEMENT_CATEGORIES: List[tuple[str, tuple[str, ...]]] = [
    (FUNDS_AND_DEBT, ("declaration of nav", "redemption/payment of interest", "disclosure under regulation 51",
                      "payment of interest and principal")),
    ("Buyback", ("buyback", "buy back", "buy-back")),
    ("Dividend", ("dividend",)),
    ("Record date", ("record date",)),
    ("Bonus / split", ("bonus", "sub-division", "stock split", "split of")),
    ("Securities issue / fund raising", ("rights issue", "fund raising", "fundraising", "qip", "qualified institutional placement",
                                         "preferential", "debentures", "ncd", "allotment of securities", "issue of securities")),
    ("Mergers & acquisitions", ("merger", "amalgamation", "acquisition", "scheme of arrangement", "demerger", "takeover")),
    ("Insolvency", ("insolvency", "cirp", "winding up")),
    ("Orders & contracts", ("bagging", "receipt of order", "receiving of order", "new order", "contract", "agreements")),
    ("Business updates", ("capacity addition", "commencement of commercial production", "commencement or postponement",
                          "commencement of commercial operations")),
    ("Management change", ("appointment", "resignation", "cessation", "change in directors", "change in directorate",
                           "change in management", "key managerial", "kmp")),
    ("Credit rating", ("credit rating", "rating")),
    ("Shareholding / promoter", ("promoter", "shareholding", "pledge", "encumbrance")),
    ("Financial results", ("financial result", "outcome of board meeting")),
    ("Investor meetings & calls", ("analyst", "investor meet", "earnings call", "investor presentation", "con. call", "conference call")),
    ("Shareholder meetings", ("shareholders meeting", "shareholders meetings", "general meeting", "postal ballot", "agm", "egm")),
    ("Board meeting", ("board meeting",)),
    ("Trading window / compliance", ("trading window", "compliance certificate", "newspaper publication",
                                     "loss of share certificate", "annual disclosure", "amendment to aoa", "amendment to moa")),
    ("Regulatory / legal", ("penalty", "litigation", "court", "tribunal", "show cause",
                            "orders passed", "actions initiated")),
    ("Press release", ("press release",)),
]
_RULES = [(cat, re.compile(r"\b(?:" + "|".join(re.escape(w) for w in words) + r")\b")) for cat, words in ANNOUNCEMENT_CATEGORIES]
FEED_CATEGORY = {
    "results": "Financial results",
    "board_meetings": "Board meeting",
    "insider_trading": "Insider trading disclosure",
    "shareholding": "Shareholding pattern",
}
CATEGORIES = sorted({c for c, _ in ANNOUNCEMENT_CATEGORIES} | set(FEED_CATEGORY.values()) | {"Other"})

_SUFFIXES = re.compile(r"\b(limited|ltd|pvt|private|the|inc|corporation|corp)\b")


def normalize_name(name: str) -> str:
    n = re.sub(r"[^a-z0-9& ]+", " ", name.lower())
    return re.sub(r"\s+", " ", _SUFFIXES.sub(" ", n)).strip()


def classify(feed_key: str, description: str) -> str:
    if feed_key in FEED_CATEGORY:
        return FEED_CATEGORY[feed_key]
    text = description.lower()
    for category, rx in _RULES:
        if rx.search(text):
            return category
    return "Other"


def parse_time(raw: str) -> Optional[str]:
    """NSE writes 'DD-Mon-YYYY HH:MM[:SS]' in IST."""
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M"):
        try:
            return datetime.strptime(raw.strip(), fmt).replace(tzinfo=IST).astimezone(timezone.utc).isoformat()
        except ValueError:
            continue
    return None


_TICKER_PREFIX = re.compile(r"^([A-Z0-9][A-Z0-9&-]{1,19}):\s+")


def _headline(feed_key: str, description: str, company: str) -> str:
    d = _TICKER_PREFIX.sub("", " ".join(description.split()))
    if feed_key == "shareholding":
        m = re.search(r"AS ON DATE\s*:\s*([0-9A-Za-z-]+)", d)
        return f"Shareholding pattern filed{f' (as on {m.group(1)})' if m else ''}"
    if feed_key == "insider_trading":
        m = re.search(r"TYPE OF SECURITY\s*:\s*([^|]+)", d)
        return f"Insider trading disclosure{f' ({m.group(1).strip()})' if m else ''}"
    if feed_key == "results":
        parts = dict(p.split(":", 1) for p in (x.strip() for x in d.split("|")) if ":" in p)
        bits = [parts.get("RELATING TO"), parts.get("AUDITED/UNAUDITED"), f"period ended {parts['PERIOD ENDED'].strip()}" if parts.get("PERIOD ENDED") else None]
        return "Results filed: " + ", ".join(b.strip() for b in bits if b) if any(bits) else d
    return d.replace(f"{company} has informed the Exchange ", "").strip() or d


def parse_feed(feed: Feed, xml_text: str) -> List[Dict[str, Any]]:
    root = ET.fromstring(xml_text)
    items: List[Dict[str, Any]] = []
    for it in root.iter("item"):
        company = " ".join((it.findtext("title") or "").split())
        link = (it.findtext("link") or "").strip()
        desc = (it.findtext("description") or "").strip()
        published = parse_time(it.findtext("pubDate") or "")
        hint = _TICKER_PREFIX.match(" ".join(desc.split()))
        if not company or not published:
            continue
        items.append({
            "id": hashlib.sha1(f"{feed.key}|{company}|{link}|{published}|{desc}".encode()).hexdigest()[:16],  # noqa: S324
            "company": company,
            "symbol_hint": hint.group(1) if hint else None,
            "category": classify(feed.key, desc),
            "headline": _headline(feed.key, desc, company),
            "detail": " ".join(desc.split()),
            "published_at": published,
            "url": link or None,
            "document_type": document_type(link),
            "feed": feed.key,
        })
    return items


def document_type(link: str) -> str | None:
    """What the exchange link points at. NSE posts some disclosures only as XBRL
    data files (XML), which a browser shows as raw markup, so the UI labels them."""
    if not link:
        return None
    ext = link.split("?", 1)[0].rsplit(".", 1)[-1].lower() if "." in link.rsplit("/", 1)[-1] else ""
    return {"pdf": "pdf", "xml": "xbrl", "zip": "zip"}.get(ext, "page")


async def fetch_feed_text(client: httpx.AsyncClient, feed: Feed) -> str:
    r = await client.get(feed.url, headers={"User-Agent": USER_AGENT})
    r.raise_for_status()
    if len(r.content) > MAX_FEED_BYTES:
        raise ValueError("feed too large")
    return r.text


def attach_symbols(items: List[Dict[str, Any]], names: Dict[str, str]) -> None:
    """names maps normalised company name -> NSE symbol (from the instrument master)."""
    for i in items:
        # The exchange's own ticker prefix wins; otherwise an exact, unique name match; otherwise no symbol.
        i["symbol"] = i.pop("symbol_hint", None) or names.get(normalize_name(i["company"]))


def describe_error(e: BaseException) -> str:
    """Short, user-safe reason. An HTTP refusal names its status: 403 from NSE usually means it blocks the
    server's network (common for cloud hosts), which no retry will fix."""
    if isinstance(e, httpx.HTTPStatusError):
        return f"NSE answered HTTP {e.response.status_code}"
    if isinstance(e, httpx.TimeoutException):
        return "NSE did not answer in time"
    return type(e).__name__


def failure_summary(feeds: Dict[str, Dict[str, Any]]) -> str:
    reasons = sorted({f["error"] for f in feeds.values() if not f.get("ok") and f.get("error")})
    return "; ".join(reasons)


async def load_filings(names: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Fetch every feed. Returns items (newest first, de-duplicated), per-feed status and a fetch time."""
    status: Dict[str, Dict[str, Any]] = {}
    items: List[Dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
        results = await asyncio.gather(*(fetch_feed_text(client, f) for f in FEEDS), return_exceptions=True)
    for feed, res in zip(FEEDS, results, strict=True):
        if isinstance(res, BaseException):
            reason = describe_error(res)
            logger.warning("Filings feed %s failed: %s", feed.key, reason)
            status[feed.key] = {"label": feed.label, "ok": False, "count": 0, "error": reason}
            continue
        try:
            parsed = parse_feed(feed, res)
        except Exception as e:
            logger.warning("Filings feed %s could not be parsed: %s", feed.key, type(e).__name__)
            status[feed.key] = {"label": feed.label, "ok": False, "count": 0, "error": "parse error"}
            continue
        status[feed.key] = {"label": feed.label, "ok": True, "count": len(parsed)}
        items.extend(parsed)
    seen: set[str] = set()
    unique = []
    for i in sorted(items, key=lambda x: x["published_at"], reverse=True):
        if i["id"] not in seen:
            seen.add(i["id"])
            unique.append(i)
    attach_symbols(unique, names or {})
    return {"items": unique, "feeds": status, "fetched_at": datetime.now(timezone.utc).isoformat()}
