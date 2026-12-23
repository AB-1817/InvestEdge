"""Angel One SmartAPI adapter (fallback). Needs API key, client code, PIN and TOTP secret."""
import logging
import threading
import time
from datetime import timedelta
from typing import Any, Dict, Optional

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

logger = logging.getLogger("investedge.data.angel")
BASE = "https://apiconnect.angelone.in"
SCRIP_MASTER_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
# (exchange, token) for indices; equities come from the scrip master.
INDEX_TOKENS = {"^NSEI": ("NSE", "99926000"), "^NSEBANK": ("NSE", "99926009"), "^BSESN": ("BSE", "99919000")}
SESSION_TTL = 6 * 3600


class AngelProvider(MarketDataProvider):
    name = "angel"

    def __init__(self, api_key: Any, client_code: Any, pin: Any, totp_secret: Any, client: Optional[httpx.Client] = None) -> None:
        self._key, self._code, self._pin, self._totp = api_key, client_code, pin, totp_secret
        self._client = client or httpx.Client(timeout=10)
        self._jwt: Optional[str] = None
        self._jwt_at = 0.0
        self._tokens: Dict[str, str] = {}
        self._lock = threading.Lock()

    def configured(self) -> bool:
        return all([self._key, self._code, self._pin, self._totp])

    def _headers(self, auth: bool = True) -> dict[str, str]:
        h = {"Content-Type": "application/json", "Accept": "application/json", "X-UserType": "USER",
             "X-SourceID": "WEB", "X-ClientLocalIP": "127.0.0.1", "X-ClientPublicIP": "127.0.0.1",
             "X-MACAddress": "00:00:00:00:00:00", "X-PrivateKey": self._key}
        if auth:
            h["Authorization"] = f"Bearer {self._jwt}"
        return h

    def _login(self) -> None:
        import pyotp
        try:
            r = self._client.post(BASE + "/rest/auth/angelbroking/user/v1/loginByPassword", headers=self._headers(False),
                                  json={"clientcode": self._code, "password": self._pin,
                                        "totp": pyotp.TOTP(self._totp).now()})
            body = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise ProviderError(f"angel login failed: {e}") from e
        jwt = (body.get("data") or {}).get("jwtToken")
        if not body.get("status") or not jwt:
            raise ProviderError(f"angel login rejected: {body.get('message')}")
        self._jwt, self._jwt_at = jwt, time.monotonic()

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.configured():
            raise ProviderNotConfigured("Angel credentials not set")
        with self._lock:
            if not self._jwt or time.monotonic() - self._jwt_at > SESSION_TTL:
                self._login()
        try:
            r = self._client.post(BASE + path, headers=self._headers(), json=payload)
        except httpx.HTTPError as e:
            raise ProviderError(f"angel network error: {e}") from e
        if r.status_code in (401, 403):
            self._jwt = None
            raise ProviderError("angel session rejected")
        if r.status_code >= 400:
            raise ProviderError(f"angel HTTP {r.status_code}")
        try:
            body = r.json()
        except ValueError as e:
            raise ProviderError("angel returned invalid JSON") from e
        if body.get("status") is False:
            raise ProviderError(f"angel error: {body.get('message')}")
        return dict(body)

    def _load_tokens(self) -> None:
        try:
            rows = self._client.get(SCRIP_MASTER_URL, timeout=60).json()
        except (httpx.HTTPError, ValueError) as e:
            raise ProviderError(f"angel scrip master unavailable: {e}") from e
        if not isinstance(rows, list):
            raise ProviderError("angel scrip master returned an unexpected payload")
        self._tokens = {r["symbol"][:-3]: r["token"] for r in rows
                        if r.get("exch_seg") == "NSE" and str(r.get("symbol", "")).endswith("-EQ")}

    def _resolve(self, symbol: str) -> Any:
        s = symbol.upper()
        if s in INDEX_TOKENS:
            return INDEX_TOKENS[s]
        base = s.replace(".NS", "").replace(".BO", "")
        if not self._tokens:
            self._load_tokens()
        tok = self._tokens.get(base)
        if not tok:
            raise SymbolNotFound(f"{base} not in Angel scrip master")
        return "NSE", tok

    def quote(self, symbol: str) -> Quote:
        ex, tok = self._resolve(symbol)
        body = self._post("/rest/secure/angelbroking/market/v1/quote/",
                          {"mode": "FULL", "exchangeTokens": {ex: [tok]}})
        rows = (body.get("data") or {}).get("fetched") or []
        if not rows or rows[0].get("ltp") is None:
            raise SymbolNotFound(f"no quote for {symbol}")
        r = rows[0]
        price = float(r["ltp"])
        prev = float(r["close"]) if r.get("close") else None
        pct = round((price - prev) / prev * 100, 2) if prev else None
        return Quote(symbol, price, prev, pct, r.get("tradeVolume"), self.name, utcnow_iso())

    def history(self, symbol: str, period: str) -> HistoryResult:
        ex, tok = self._resolve(symbol)
        to_d = utcnow()
        from_d = to_d - timedelta(days=period_to_days(period))
        body = self._post("/rest/secure/angelbroking/historical/v1/getCandleData", {
            "exchange": ex, "symboltoken": tok, "interval": "ONE_DAY",
            "fromdate": from_d.strftime("%Y-%m-%d 09:15"), "todate": to_d.strftime("%Y-%m-%d 15:30")})
        df = candles_to_frame(body.get("data") or [])
        if df.empty:
            raise SymbolNotFound(f"no candles for {symbol}")
        return HistoryResult(df, self.name, df.index[-1].isoformat())
