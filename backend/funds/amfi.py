"""Every mutual fund scheme and its NAV, from the files AMFI publishes for the industry.

Two public files are used: the daily list of latest NAVs, and the NAVs for a range of dates. Returns compare the
latest NAV with the one a year, three years and five years earlier, so rankings need a handful of downloads, not
one per fund. AMFI's site terms describe personal use: get its permission before a commercial launch, or set
AMFI_FUNDS=false.
"""
import functools
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Tuple

import httpx

from config import get_settings
from funds.categories import Category, classify

logger = logging.getLogger("investedge.funds")

LATEST_URL = "https://portal.amfiindia.com/spages/NAVAll.txt"
RANGE_URL = "https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx"
SOURCE = "AMFI"
USER_AGENT = "InvestEdge-research/1.0"
PERIODS = {"1y": 1, "3y": 3, "5y": 5}
REFRESH_SECONDS = 6 * 3600
RETRY_SECONDS = 300
ACTIVE_WITHIN = timedelta(days=10)     # an older NAV means the scheme has stopped publishing
LOOKBACK = timedelta(days=6)           # covers weekends and holidays before the target date
MIN_SCHEMES = 1000                     # fewer than this is an error page or a cut-off file, not the industry
MIN_HISTORY = 100                      # the same check for an older date


class FundsUnavailable(Exception):
    pass


@dataclass
class Scheme:
    code: int
    name: str
    house: str
    plan: str                          # "direct" | "regular" | "" when AMFI doesn't say
    option: str                        # "growth" | "idcw" | "other"
    option_label: str
    isin: Optional[str]
    category: Category
    nav: float
    nav_date: date
    prev_nav: Optional[float] = None
    returns: Dict[str, float] = field(default_factory=dict)   # yearly %, by period


def _option(label: str, name: str) -> str:
    text = f"{label} {name}".lower() if not label else label.lower()
    if re.search(r"idcw|dividend|income distribution|payout|reinvest", text):
        return "idcw"
    return "growth" if "growth" in text else "other"


def _rows(lines: Iterable[str]) -> Iterator[Tuple[str, str, List[str]]]:
    """(category line, fund house, columns) for each scheme line in either file."""
    header = house = ""
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if ";" in line:
            cols = [c.strip() for c in line.split(";")]
            if cols[0].isdigit() and len(cols) == 8:
                yield header, house, cols
        elif re.search(r"schemes\s*\(", line, re.I):
            header = line
        else:
            house = line


def _nav(text: str) -> Optional[float]:
    try:
        v = float(text.replace(",", ""))
    except ValueError:
        return None
    return v if v > 0 else None


@functools.lru_cache(maxsize=4096)
def _date(text: str) -> Optional[date]:
    try:
        return datetime.strptime(text, "%d-%b-%Y").date()
    except ValueError:
        return None


def parse_latest(lines: Iterable[str]) -> Dict[int, Scheme]:
    out: Dict[int, Scheme] = {}
    cats: Dict[str, Category] = {}
    for header, house, c in _rows(lines):
        nav, when = _nav(c[6]), _date(c[7])
        if nav is None or when is None:
            continue
        cat = cats.get(header) or cats.setdefault(header, classify(header))
        plan = "direct" if "direct" in c[4].lower() else "regular" if "regular" in c[4].lower() else ""
        out[int(c[0])] = Scheme(int(c[0]), re.sub(r"\s+", " ", c[3]).rstrip(". "), house, plan, _option(c[5], c[3]), c[5],
                                c[1] if c[1] not in ("", "-") else None, cat, nav, when)
    if not out:
        return out
    newest = max(s.nav_date for s in out.values() if s.nav_date <= date.today() + timedelta(days=3))
    return {k: s for k, s in out.items() if s.nav_date >= newest - ACTIVE_WITHIN}


def parse_range(lines: Iterable[str], keep: Dict[int, Scheme]) -> Dict[int, List[Tuple[date, float]]]:
    out: Dict[int, List[Tuple[date, float]]] = {}
    for _, _, c in _rows(lines):
        code = int(c[0])
        nav, when = _nav(c[6]), _date(c[7])
        if code in keep and nav is not None and when is not None:
            out.setdefault(code, []).append((when, nav))
    for v in out.values():
        v.sort()
    return out


def years_before(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year - years)
    except ValueError:                 # 29 February
        return d.replace(year=d.year - years, day=28)


# Yearly % outside these limits is a change of unit value (say one unit of 100 rupees becoming ten of 10), which AMFI's file
# doesn't mark. A liquid fund "falling" 89% is that, not a loss. Such a figure is dropped, never shown or ranked.
PLAUSIBLE = {"Debt": (-25.0, 25.0), "Hybrid": (-45.0, 80.0)}
PLAUSIBLE_OTHER = (-75.0, 300.0)


def yearly_return(then: float, now: float, days: int, group: str) -> Optional[float]:
    if then <= 0 or days < 300:
        return None
    pct = ((now / then) ** (365.25 / days) - 1) * 100
    low, high = PLAUSIBLE.get(group, PLAUSIBLE_OTHER)
    return round(pct, 2) if low < pct < high else None


def _stream(url: str, params: Optional[Dict[str, str]] = None) -> Iterator[str]:
    with httpx.stream("GET", url, params=params, timeout=60, follow_redirects=True,
                      headers={"User-Agent": USER_AGENT}) as r:
        r.raise_for_status()
        yield from r.iter_lines()


def _range_lines(start: date, end: date) -> Iterator[str]:
    return _stream(RANGE_URL, {"frmdt": start.strftime("%d-%b-%Y"), "todt": end.strftime("%d-%b-%Y")})


class FundDirectory:
    """All active schemes, held in memory and refreshed a few times a day. A failed refresh keeps the last good list;
    its date is always shown, so old figures can't pass for new ones."""

    def __init__(self, latest: Callable[[], Iterable[str]] = lambda: _stream(LATEST_URL),
                 ranged: Callable[[date, date], Iterable[str]] = _range_lines) -> None:
        self._latest, self._ranged = latest, ranged
        self._lock = threading.Lock()
        self._schemes: Dict[int, Scheme] = {}
        self._loaded = self._tried = 0.0
        self.as_of: Optional[date] = None
        self.missing_periods: List[str] = []

    def load(self) -> None:
        schemes = parse_latest(self._latest())
        if len(schemes) < MIN_SCHEMES:
            raise FundsUnavailable(f"AMFI's file listed only {len(schemes)} schemes")
        # Overnight and liquid funds are dated ahead over weekends, so take the date most schemes share.
        dates = [s.nav_date for s in schemes.values()]
        anchor = max(set(dates), key=dates.count)
        try:
            for code, navs in parse_range(self._ranged(anchor - timedelta(days=7), anchor), schemes).items():
                before = [n for d, n in navs if d < schemes[code].nav_date]
                schemes[code].prev_nav = before[-1] if before else None
        except (httpx.HTTPError, OSError) as e:
            logger.warning("AMFI recent NAVs failed: %s", e.__class__.__name__)
        missing = []
        for label, years in PERIODS.items():
            target = years_before(anchor, years)
            try:
                found = parse_range(self._ranged(target - LOOKBACK, target), schemes)
            except (httpx.HTTPError, OSError) as e:
                logger.warning("AMFI NAVs for %s failed: %s", label, e.__class__.__name__)
                found = {}
            if len(found) < MIN_HISTORY:
                missing.append(label)
                continue
            for code, navs in found.items():
                s = schemes[code]
                r = None if s.option == "idcw" else yearly_return(navs[-1][1], s.nav, (s.nav_date - navs[-1][0]).days, s.category.group)
                if r is not None:
                    s.returns[label] = r
        self._schemes, self.as_of, self.missing_periods = schemes, anchor, missing
        self._loaded = time.monotonic()
        logger.info("AMFI funds loaded: %d schemes as of %s, missing periods %s", len(schemes), anchor, missing)

    def schemes(self) -> Dict[int, Scheme]:
        """The current list, loading or refreshing it if due. Raises FundsUnavailable when there is nothing to show."""
        if not get_settings().amfi_funds:
            raise FundsUnavailable("mutual fund data is turned off on this server")
        if self._due():
            # The first load has to be waited for; a refresh doesn't, so others keep reading the current list.
            if self._lock.acquire(blocking=not self._schemes):
                try:
                    if self._due():
                        self._tried = time.monotonic()
                        self.load()
                except (httpx.HTTPError, OSError, FundsUnavailable) as e:
                    logger.warning("AMFI load failed: %s", e)
                finally:
                    self._lock.release()
        if not self._schemes:
            raise FundsUnavailable("AMFI's NAV file could not be read")
        return self._schemes

    def _due(self) -> bool:
        now = time.monotonic()
        stale = not self._schemes or self.missing_periods or now - self._loaded > REFRESH_SECONDS
        return bool(stale) and (not self._tried or now - self._tried > RETRY_SECONDS)

    # ── Questions asked of the list ─────────────────────────────────────────────

    def variants(self, s: Scheme) -> List[Scheme]:
        return sorted((x for x in self.schemes().values() if x.name == s.name and x.house == s.house),
                      key=lambda x: (x.option != "growth", x.plan != "direct", x.option_label, x.code))

    def search(self, query: str, limit: int) -> List[Scheme]:
        """One scheme per fund (its Direct growth plan where there is one), best match first."""
        words = re.findall(r"[a-z0-9&]+", query.lower())
        if not words:
            return []
        best: Dict[Tuple[str, str], Tuple[Tuple[int, bool, bool, int], Scheme]] = {}
        for s in self.schemes().values():
            name = s.name.lower()
            tokens = re.findall(r"[a-z0-9&]+", name)
            if not all(any(t.startswith(w) for t in tokens) for w in words):
                continue
            rank = (0 if name.startswith(" ".join(words)) else 1, s.option != "growth", s.plan != "direct", s.code)
            key = (s.house, s.name)
            if key not in best or rank < best[key][0]:
                best[key] = (rank, s)
        return [s for _, s in sorted(best.values(), key=lambda v: (v[0][0], len(v[1].name), v[1].name))[:limit]]

    def ranked(self, category: str, plan: str, period: str) -> List[Scheme]:
        """Growth plans in one category with a full period behind them, highest return first."""
        one: Dict[Tuple[str, str], Scheme] = {}
        for s in self.schemes().values():
            if (s.category.name == category and s.category.rankable and s.plan == plan and s.option == "growth"
                    and period in s.returns):
                key = (s.house, s.name)
                if key not in one or s.code < one[key].code:   # a fund can list two growth series; count it once
                    one[key] = s
        return sorted(one.values(), key=lambda s: (-s.returns[period], s.name))

    def standing(self, s: Scheme, period: str) -> Optional[Dict[str, Any]]:
        if not s.category.rankable or s.option != "growth" or period not in s.returns:
            return None
        peers = self.ranked(s.category.name, s.plan, period)
        if len(peers) < 5:
            return None                # third of four says nothing
        values = sorted(p.returns[period] for p in peers)
        mid = len(values) // 2
        return {"rank": 1 + sum(1 for v in values if v > s.returns[period]), "of": len(peers),
                "median": round(values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2, 2)}

    def categories(self) -> List[Dict[str, Any]]:
        funds: Dict[Category, set[Tuple[str, str]]] = {}
        for s in self.schemes().values():
            funds.setdefault(s.category, set()).add((s.house, s.name))
        return [{"group": c.group, "name": c.name, "rankable": c.rankable, "funds": len(v)}
                for c, v in sorted(funds.items(), key=lambda kv: (kv[0].group, kv[0].name))]


directory = FundDirectory()


def as_of_iso(d: Optional[date]) -> str:
    return d.isoformat() if d else datetime.now(timezone.utc).isoformat()
