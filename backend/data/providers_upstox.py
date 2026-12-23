"""Upstox v2 REST adapter (primary). Requires a daily OAuth access token in UPSTOX_ACCESS_TOKEN."""
import logging
from datetime import timedelta
from typing import Any, Optional, cast
from urllib.parse import quote as urlquote

import httpx

from .base import (
    HistoryResult,
    MarketDataProvider,
    ProviderError,
    ProviderNotConfigured,
    Quote,
    SymbolNotFound,
    candles_to_frame,
    period_to_days,
    utcnow,
    utcnow_iso,
)
from .instruments import InstrumentMaster
from .instruments import master as default_master

logger = logging.getLogger("investedge.data.upstox")
BASE = "https://api.upstox.com/v2"


class UpstoxProvider(MarketDataProvider):
    name = "upstox"
    redistribution_licensed = False  # see LICENSING.md: confirm terms before public launch

    def __init__(self, access_token: Optional[str], client: Optional[httpx.Client] = None,
                 instruments: Optional[InstrumentMaster] = None):
        self._token = access_token
        self._client = client or httpx.Client(timeout=10)
        self._master = instruments or default_master

    def configured(self) -> bool:
        return bool(self._token)

    def _get(self, path: str, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        if not self._token:
            raise ProviderNotConfigured("UPSTOX_ACCESS_TOKEN not set")
        try:
            r = self._client.get(BASE + path, params=params,
                                 headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"})
        except httpx.HTTPError as e:
            raise ProviderError(f"upstox network error: {e}") from e
        if r.status_code in (401, 403):
            raise ProviderError("upstox rejected the access token (expired? tokens are valid for one day)")
        if r.status_code == 429:
            raise ProviderError("upstox rate limit")
        if r.status_code >= 500:
            raise ProviderError(f"upstox HTTP {r.status_code}")
        if r.status_code >= 400:
            raise SymbolNotFound(f"upstox HTTP {r.status_code}")
        try:
            return cast(dict[str, Any], r.json())
        except ValueError as e:
            raise ProviderError("upstox returned invalid JSON") from e

    def _key(self, symbol: str) -> str:
        key = self._master.upstox_key(symbol)
        if not key:
            raise SymbolNotFound(f"{symbol} not in instrument master")
        return key

    def quote(self, symbol: str) -> Quote:
        key = self._key(symbol)
        data = self._get("/market-quote/quotes", {"instrument_key": key}).get("data") or {}
        rec = next(iter(data.values()), None)
        if not rec or rec.get("last_price") is None:
            raise SymbolNotFound(f"no quote for {symbol}")
        price = float(rec["last_price"])
        prev = (rec.get("ohlc") or {}).get("close")
        prev = float(prev) if prev else None
        pct = round((price - prev) / prev * 100, 2) if prev else None
        return Quote(symbol, price, prev, pct, rec.get("volume"), self.name, utcnow_iso())

    def history(self, symbol: str, period: str) -> HistoryResult:
        key = self._key(symbol)
        to_d = utcnow().date()
        from_d = to_d - timedelta(days=period_to_days(period))
        path = f"/historical-candle/{urlquote(key, safe='')}/day/{to_d.isoformat()}/{from_d.isoformat()}"
        candles = (self._get(path).get("data") or {}).get("candles") or []
        df = candles_to_frame(candles)
        if df.empty:
            raise SymbolNotFound(f"no candles for {symbol}")
        return HistoryResult(df, self.name, df.index[-1].isoformat())
