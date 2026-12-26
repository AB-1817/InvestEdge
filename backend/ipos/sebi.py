"""SEBI's public list of offer documents: drafts, red herring prospectuses and final prospectuses.

Only the newest 25 of each kind are on the page, so they are stored as they appear and the archive grows from there.
SEBI lists main-board issues. SME issues file their drafts with the exchanges and don't appear here.
"""
import codecs
import html
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import List, Optional
from urllib.parse import quote, urlsplit

import httpx

SOURCE = "SEBI"
USER_AGENT = "InvestEdge-research/1.0"
LIST_URL = "https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListing=yes&sid=3&ssid=15&smid={smid}"
LISTS = {"draft": 10, "rhp": 11, "prospectus": 12}
MAX_PDF_BYTES = 15_000_000


# The page is UTF-8 with the odd Windows-1252 dash in it.
codecs.register_error("cp1252", lambda e: (e.object[e.start:e.end].decode("cp1252", "replace"), e.end) if isinstance(e, UnicodeDecodeError) else ("", e.end))


class IposUnavailable(Exception):
    pass


@dataclass(frozen=True)
class Filing:
    sebi_id: int
    company: str
    slug: str
    stage: str            # draft | rhp | prospectus
    kind: str             # document | update (an addendum or corrigendum)
    title: str
    url: str
    pdf_url: Optional[str]
    filed_on: date


_ROW = re.compile(r"<tr[^>]*>\s*<td>\s*([A-Z][a-z]{2} \d{1,2}, \d{4})\s*</td>(.*?)</tr>", re.S)
_PAGE = re.compile(r'<a\s+href="(https://www\.sebi\.gov\.in/filings/public-issues/[^"]+_(\d+)\.html)"', re.I)
_SPLIT = re.compile(r"\s*[-–—:(]*\s*\b(?:U?DRHP|RHP|addendum|corrigendum|notice|updated|pre-?filed|abridged|red herring|draft|prospectus)\b.*$", re.I | re.S)


def _on_sebi(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.hostname == "www.sebi.gov.in"


def slugify(company: str) -> str:
    name = re.sub(r"[^a-z0-9]+", " ", company.lower().replace("&", " and ")).strip()
    return re.sub(r" (?:limited?|ltd)$", "", name).replace(" ", "-")[:120]


def parse_list(page: str, stage: str) -> List[Filing]:
    out = []
    for day, cell in _ROW.findall(page):
        link = _PAGE.search(cell)
        shown = re.search(r'class="points">(.*?)(?:<br|</a>)', cell, re.S)
        if not link or not shown:
            continue
        title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", shown[1]))).strip()
        company = _SPLIT.sub("", title).strip(" -–—,")
        company = re.sub(r"\bLimite$", "Limited", company)      # SEBI's own typing slip
        slug = slugify(company)
        if not slug:
            continue
        pdf = re.search(r"href=\s*'(https://www\.sebi\.gov\.in/[^']+\.pdf)'", cell, re.I)
        pdf_url = quote(html.unescape(pdf[1]), safe=":/%&(),+'") if pdf else None
        # A final prospectus is sometimes put in the red herring list.
        final = re.search(r"prospectus", title, re.I) and not re.search(r"red herring|abridged|draft|DRHP|RHP", title, re.I)
        out.append(Filing(
            sebi_id=int(link[2]), company=company[:200], slug=slug, stage="prospectus" if stage == "rhp" and final else stage,
            kind="update" if re.search(r"addendum|corrigendum|notice", title, re.I) else "document",
            title=title[:300], url=html.unescape(link[1])[:500], pdf_url=pdf_url if pdf_url and len(pdf_url) <= 1000 and _on_sebi(pdf_url) else None,
            filed_on=datetime.strptime(day, "%b %d, %Y").date()))
    return out


def fetch_list(stage: str) -> List[Filing]:
    try:
        r = httpx.get(LIST_URL.format(smid=LISTS[stage]), timeout=30, headers={"User-Agent": USER_AGENT})
        r.raise_for_status()
    except httpx.HTTPError as e:
        raise IposUnavailable(f"SEBI's filing list did not answer ({e.__class__.__name__})") from None
    found = parse_list(r.content.decode("utf-8", errors="cp1252"), stage)
    if not found:
        raise IposUnavailable("SEBI's filing list could not be read")
    return found


def fetch_pdf(url: str) -> bytes:
    if not _on_sebi(url):
        raise IposUnavailable("not a SEBI document")
    data = bytearray()
    try:
        with httpx.stream("GET", url, timeout=60, headers={"User-Agent": USER_AGENT}) as r:
            r.raise_for_status()
            for chunk in r.iter_bytes():
                data += chunk
                if len(data) > MAX_PDF_BYTES:
                    raise IposUnavailable("the document is too large to read")
    except httpx.HTTPError as e:
        raise IposUnavailable(f"SEBI's document did not download ({e.__class__.__name__})") from None
    if not data.startswith(b"%PDF"):
        raise IposUnavailable("SEBI did not return a PDF")
    return bytes(data)
