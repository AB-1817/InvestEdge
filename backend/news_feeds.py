"""Market headlines from Indian financial publishers' public RSS feeds.

Why this exists: Yahoo's per-ticker news lists are sparse and unordered, so taking a few items per ticker gave
a mix of weeks-old stories. Publisher market feeds update through the day.

What this does and does not do:
- Each headline keeps its publisher, publication time and a link to the publisher's article. Only the
  headline is shown; article text is never copied.
- Items are merged across feeds, de-duplicated by headline and sorted newest first.
- A feed that fails is reported in `feeds`; if every feed fails the caller gets an "unavailable" answer.
- Headlines are not scored or labelled. Filtering by a term is a plain case-insensitive match on the title.
- Redistribution terms differ by publisher and have not been reviewed: set PUBLISHER_RSS_NEWS=false to turn
  this off until they have.
"""
import asyncio
import html
import logging
import re
from dataclasses import dataclass
from datetime import timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional

import httpx
from defusedxml import ElementTree as ET

logger = logging.getLogger("investedge.news")

USER_AGENT = "InvestEdge-research/1.0"
MAX_FEED_BYTES = 3_000_000


@dataclass(frozen=True)
class Feed:
    key: str
    url: str
    publisher: str


FEEDS = [
    Feed("et_markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms", "The Economic Times"),
    Feed("livemint_markets", "https://www.livemint.com/rss/markets", "Mint"),
    Feed("bs_markets", "https://www.business-standard.com/rss/markets-106.rss", "Business Standard"),
    Feed("businessline_markets", "https://www.thehindubusinessline.com/markets/feeder/default.rss", "BusinessLine"),
]
SOURCE = "Publisher RSS feeds (" + ", ".join(f.publisher for f in FEEDS) + ")"


def parse_time(raw: str) -> Optional[str]:
    try:
        dt = parsedate_to_datetime(raw.strip())
    except (TypeError, ValueError, IndexError):
        return None
    if dt.tzinfo is None:
        return None  # a time without a zone can't be ordered honestly against the others
    return dt.astimezone(timezone.utc).isoformat()


def clean_title(raw: str) -> str:
    # Some feeds double-escape ("day&amp;#39;s") or drop the ampersand ("day#39;s").
    text = html.unescape(html.unescape(raw))
    text = re.sub(r"(?<!&)#(\d{2,4});", lambda m: chr(int(m.group(1))), text)
    return " ".join(text.split())


def _key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def parse_feed(feed: Feed, xml_text: str) -> List[Dict[str, Any]]:
    root = ET.fromstring(xml_text)
    out: List[Dict[str, Any]] = []
    for node in root.iter("item"):
        title = clean_title(node.findtext("title") or "")
        published = parse_time(node.findtext("pubDate") or "")
        link = (node.findtext("link") or "").strip()
        if not title or not published:
            continue
        out.append({
            "title": title,
            "publisher": feed.publisher,
            "link": link if link.startswith("https://") else None,
            "time": published,
            "source": feed.publisher,
        })
    return out


async def fetch_feed_text(client: httpx.AsyncClient, feed: Feed) -> str:
    r = await client.get(feed.url, headers={"User-Agent": USER_AGENT})
    r.raise_for_status()
    if len(r.content) > MAX_FEED_BYTES:
        raise ValueError("feed too large")
    return r.text


def merge(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Newest first; when two feeds carry the same headline, keep the earliest-listed copy of the newest."""
    seen: set[str] = set()
    unique = []
    for i in sorted(items, key=lambda x: x["time"] or "", reverse=True):
        k = _key(i["title"])
        if k and k not in seen:
            seen.add(k)
            unique.append(i)
    return unique


def _has(title: str, term: str) -> bool:
    # Short all-caps terms (IT, AI, PSU, TCS) match case-sensitively, so "IT" doesn't match the word "it".
    if len(term) <= 3 and term.isupper():
        return re.search(r"\b" + re.escape(term) + r"\b", title) is not None
    return re.search(r"\b" + re.escape(term.lower()) + r"\b", title.lower()) is not None


def matches(title: str, terms: List[str], require_all: bool = False) -> bool:
    """Whole-word match. require_all: every term must appear (a search); otherwise any (a company's names)."""
    found = [_has(title, t) for t in terms if t]
    return bool(found) and (all(found) if require_all else any(found))


async def load_headlines() -> Dict[str, Any]:
    """Fetch every feed. Returns merged items (newest first) and per-feed status."""
    status: Dict[str, Dict[str, Any]] = {}
    items: List[Dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
        results = await asyncio.gather(*(fetch_feed_text(client, f) for f in FEEDS), return_exceptions=True)
    for feed, res in zip(FEEDS, results, strict=True):
        if isinstance(res, BaseException):
            logger.warning("News feed %s failed: %s", feed.key, type(res).__name__)
            status[feed.key] = {"publisher": feed.publisher, "ok": False, "count": 0, "error": type(res).__name__}
            continue
        try:
            parsed = parse_feed(feed, res)
        except Exception as e:
            logger.warning("News feed %s could not be parsed: %s", feed.key, type(e).__name__)
            status[feed.key] = {"publisher": feed.publisher, "ok": False, "count": 0, "error": "parse error"}
            continue
        status[feed.key] = {"publisher": feed.publisher, "ok": True, "count": len(parsed)}
        items.extend(parsed)
    return {"items": merge(items), "feeds": status}
