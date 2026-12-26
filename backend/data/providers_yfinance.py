"""yfinance adapter. DEVELOPMENT ONLY: unofficial scraper, not licensed for redistribution."""
import logging
from typing import Any, Optional

import pandas as pd

from .base import (
    EarningsDatesResult,
    FundamentalsResult,
    HistoryResult,
    MarketDataProvider,
    ProviderError,
    Quote,
    StatementsResult,
    SymbolNotFound,
    utcnow_iso,
)

logger = logging.getLogger("investedge.data.yfinance")


def _ticker(symbol: str) -> str:
    s = symbol.upper()
    return s if s.startswith("^") or s.endswith((".NS", ".BO")) else s + ".NS"


class YFinanceProvider(MarketDataProvider):
    name = "yfinance-dev"
    dev_only = True

    def configured(self) -> bool:
        return True

    def history(self, symbol: str, period: str) -> HistoryResult:
        import yfinance as yf
        try:
            raw = yf.download(_ticker(symbol), period=period, interval="1d", progress=False, auto_adjust=True)
        except Exception as e:
            raise ProviderError(f"yfinance error: {e}") from e
        if raw is None or raw.empty:
            raise SymbolNotFound(f"no data for {symbol}")
        if isinstance(raw.columns, pd.MultiIndex):
            raw.columns = [c[0] for c in raw.columns]
        df = raw.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]].astype(float)
        df.index = pd.DatetimeIndex(df.index).tz_localize(None)
        df = df[df["close"].notna()]   # Yahoo adds today's row before its close is known
        if df.empty:
            raise SymbolNotFound(f"no closing prices for {symbol}")
        return HistoryResult(df, self.name, df.index[-1].isoformat())

    def quote(self, symbol: str) -> Quote:
        h = self.history(symbol, "5d").frame
        price = float(h["close"].iloc[-1])
        prev = float(h["close"].iloc[-2]) if len(h) > 1 else None
        pct = round((price - prev) / prev * 100, 2) if prev else None
        return Quote(symbol, price, prev, pct, float(h["volume"].iloc[-1]), self.name, utcnow_iso())

    def earnings_dates(self, symbol: str) -> EarningsDatesResult:
        import yfinance as yf
        try:
            ed = yf.Ticker(_ticker(symbol)).earnings_dates
        except Exception as e:
            raise ProviderError(f"yfinance error: {e}") from e
        if ed is None or ed.empty:
            raise SymbolNotFound(f"no earnings dates for {symbol}")
        return EarningsDatesResult([str(d)[:10] for d in ed.index[:12]], self.name, utcnow_iso())

    def fundamentals(self, symbol: str) -> FundamentalsResult:
        import yfinance as yf
        try:
            t = yf.Ticker(_ticker(symbol))
            info = dict(t.info or {})
        except Exception as e:
            raise ProviderError(f"yfinance error: {e}") from e
        if not info:
            raise SymbolNotFound(f"no fundamentals for {symbol}")
        if info.get("numberOfAnalystOpinions"):
            try:
                info["ratingCounts"] = _rating_counts(t.recommendations)
            except Exception as e:   # the breakdown is an extra; the rest of the profile still stands
                logger.info("no rating breakdown for %s: %s", symbol, e)
        return FundamentalsResult(info, self.name, utcnow_iso())

    def statements(self, symbol: str) -> StatementsResult:
        import yfinance as yf
        try:
            t = yf.Ticker(_ticker(symbol))
            quarterly, yearly, sheet = t.quarterly_income_stmt, t.income_stmt, t.balance_sheet
            currency = (t.info or {}).get("financialCurrency")
        except Exception as e:
            raise ProviderError(f"yfinance error: {e}") from e
        if (quarterly is None or quarterly.empty) and (yearly is None or yearly.empty):
            raise SymbolNotFound(f"no statements for {symbol}")
        if not currency:
            raise ProviderError(f"yfinance did not say which currency {symbol} reports in")
        size = 1e7 if currency == "INR" else 1e6
        lines: dict[str, tuple[str, ...]] = {"revenue": ("Total Revenue", "Operating Revenue"), "profit": ("Net Income",)}
        held: dict[str, tuple[str, ...]] = {"net_worth": ("Stockholders Equity",), "borrowings": ("Total Debt",)}
        return StatementsResult(str(currency), "crore" if currency == "INR" else "million",
                                _periods([(quarterly, lines)], size), _periods([(yearly, lines), (sheet, held)], size), self.name, utcnow_iso())


RATINGS = {"strongBuy": "strong_buy", "buy": "buy", "hold": "hold", "sell": "sell", "strongSell": "strong_sell"}


def _rating_counts(df: Optional[pd.DataFrame]) -> Optional[dict[str, int]]:
    """How many analysts give each rating this month."""
    if df is None or df.empty or not {"period", *RATINGS} <= set(df.columns):
        return None
    now = df[df["period"] == "0m"]
    counts = {name: int(now.iloc[0][col]) for col, name in RATINGS.items()} if len(now) else {}
    return counts if sum(counts.values()) else None


def _periods(frames: list[tuple[Optional[pd.DataFrame], dict[str, tuple[str, ...]]]], size: float) -> list[dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for df, lines in frames:
        if df is None or df.empty:
            continue
        for name, rows in lines.items():
            present = [df.loc[r] for r in rows if r in df.index]
            if not present:
                continue
            # One line for the whole series, the fullest: mixing two definitions of revenue would invent a change.
            best = max(present, key=lambda r: int(r.notna().sum()))
            for col, v in best.items():
                if pd.notna(v):
                    end = str(col)[:7]
                    out.setdefault(end, {"end": end, "revenue": None, "profit": None})[name] = round(float(v) / size, 2)
    return [out[k] for k in sorted(out, reverse=True) if out[k]["revenue"] is not None or out[k]["profit"] is not None]
