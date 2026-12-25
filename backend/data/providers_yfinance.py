"""yfinance adapter. DEVELOPMENT ONLY: unofficial scraper, not licensed for redistribution."""
import logging

import pandas as pd

from .base import (
    EarningsDatesResult,
    FundamentalsResult,
    HistoryResult,
    MarketDataProvider,
    ProviderError,
    Quote,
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
            info = yf.Ticker(_ticker(symbol)).info or {}
        except Exception as e:
            raise ProviderError(f"yfinance error: {e}") from e
        if not info:
            raise SymbolNotFound(f"no fundamentals for {symbol}")
        return FundamentalsResult(info, self.name, utcnow_iso())
