"""Provider-neutral market data types and the MarketDataProvider interface."""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import HTTPException

OHLCV_COLUMNS = ["open", "high", "low", "close", "volume"]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def utcnow_iso() -> str:
    return utcnow().isoformat()


class ProviderError(Exception):
    """Transient/upstream failure. Counts against the provider's circuit breaker."""


class ProviderNotConfigured(ProviderError):
    """Credentials missing. Never counts as a failure; the provider is simply skipped."""


class NotSupported(ProviderError):
    """The provider does not offer this capability (e.g. fundamentals)."""


class SymbolNotFound(HTTPException):
    """A provider answered but does not know the symbol. Not a provider failure; maps to HTTP 404."""

    def __init__(self, msg: str = "symbol not found"):
        super().__init__(404, msg)


class DataUnavailable(HTTPException):
    """No provider could serve the request. Maps to HTTP 503 with the unavailable payload."""

    def __init__(self, reason: str, attempts: Optional[List[Dict[str, str]]] = None, source: str = "market-data"):
        super().__init__(503, reason)
        self.reason = reason
        self.attempts = attempts or []
        self.source = source
        self.as_of = utcnow_iso()

    def to_payload(self) -> Dict[str, Any]:
        return {"status": "unavailable", "as_of": self.as_of, "source": self.source,
                "reason": self.reason, "attempts": self.attempts}


@dataclass(frozen=True)
class Quote:
    symbol: str
    price: float
    prev_close: Optional[float]
    change_pct: Optional[float]
    volume: Optional[float]
    source: str
    as_of: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class HistoryResult:
    """OHLCV frame (lowercase columns, DatetimeIndex) plus provenance."""
    frame: pd.DataFrame
    source: str
    as_of: str  # timestamp of the last candle returned


@dataclass(frozen=True)
class FundamentalsResult:
    info: Dict[str, Any]   # yfinance-shaped keys; only the dev provider supplies this today
    source: str
    as_of: str


@dataclass(frozen=True)
class EarningsDatesResult:
    dates: List[str]       # ISO dates of past earnings announcements, newest first
    source: str
    as_of: str


@dataclass(frozen=True)
class StatementsResult:
    """Reported results, newest period first. Each period has `end` ("2026-09") and any of revenue, profit, net_worth
    and borrowings; a figure the provider doesn't have is None. Amounts are in `unit` of `currency`: crore for rupees,
    million otherwise, because some Indian companies report in dollars."""
    currency: str
    unit: str
    quarters: List[Dict[str, Any]]
    years: List[Dict[str, Any]]
    source: str
    as_of: str


_PERIOD_RE = re.compile(r"^(\d+)(d|mo|y)$")


def period_to_days(period: str) -> int:
    m = _PERIOD_RE.match(period)
    if not m:
        raise ValueError(f"Unsupported period: {period!r} (use e.g. 5d, 3mo, 1y)")
    n, unit = int(m.group(1)), m.group(2)
    return n * {"d": 1, "mo": 31, "y": 366}[unit]


def candles_to_frame(rows: List[List[Any]], tz: str = "Asia/Kolkata") -> pd.DataFrame:
    """rows: [timestamp, o, h, l, c, v, ...] in any order -> normalized daily frame."""
    if not rows:
        empty: pd.DataFrame = pd.DataFrame(columns=OHLCV_COLUMNS)
        return empty
    df = pd.DataFrame([r[:6] for r in rows], columns=["ts", *OHLCV_COLUMNS])
    idx = pd.to_datetime(df.pop("ts"), utc=True).dt.tz_convert(tz).dt.tz_localize(None).dt.normalize()
    df.index = pd.DatetimeIndex(idx, name="date")
    df = df.astype(float).sort_index()
    df = df[~df.index.duplicated(keep="last")]
    out: pd.DataFrame = df[df["close"] > 0]
    return out


class MarketDataProvider(ABC):
    name: str = "base"
    #: dev-only providers are never enabled in production
    dev_only: bool = False
    #: whether the vendor licence permits showing this data to end users of a hosted product
    redistribution_licensed: bool = False

    @abstractmethod
    def configured(self) -> bool: ...

    @abstractmethod
    def quote(self, symbol: str) -> Quote: ...

    @abstractmethod
    def history(self, symbol: str, period: str) -> HistoryResult: ...

    def fundamentals(self, symbol: str) -> FundamentalsResult:
        raise NotSupported(f"{self.name} does not provide fundamentals")

    def earnings_dates(self, symbol: str) -> EarningsDatesResult:
        raise NotSupported(f"{self.name} does not provide earnings dates")

    def statements(self, symbol: str) -> StatementsResult:
        raise NotSupported(f"{self.name} does not provide financial statements")
