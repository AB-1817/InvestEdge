"""Angel One SmartAPI adapter. Needs API key, client code, PIN and TOTP secret.

Kept within SmartAPI's published limits: requests are spaced per endpoint, daily candles are
fetched in windows of at most 2000 days, and the scrip master is scanned without building
every row as a Python object (the file is ~40 MB and would otherwise cost hundreds of MB).
"""
import json
import logging
import re
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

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
MAX_DAILY_WINDOW = 2000  # days per getCandleData call for ONE_DAY candles
# Minimum seconds between calls, per endpoint (SmartAPI: login 1/s, quote 10/s, candles 3/s).
MIN_INTERVAL = {"login": 1.0, "quote": 0.1, "candles": 0.34}
# Angel's error codes for a JWT that is invalid or has expired.
TOKEN_ERRORS = {"AG8001", "AG8002", "AG8003"}
_OBJECT = re.compile(r"\{[^{}]*\}")


class _Throttle:
    """Spaces calls to one endpoint at least `interval` seconds apart, across threads."""

    def __init__(self, interval: float, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.interval, self._clock, self._sleep = interval, clock, sleep
        self._next = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = self._clock()
            if now < self._next:
                self._sleep(self._next - now)
                now = self._next
            self._next = now + self.interval


def parse_scrip_master(text: str) -> Dict[str, str]:
    """NSE equity symbol -> token, from the scrip master text."""
    out: Dict[str, str] = {}
    for m in _OBJECT.finditer(text):
        chunk = m.group(0)
        if "-EQ" not in chunk or "NSE" not in chunk:
            continue
        try:
            r = json.loads(chunk)
        except ValueError:
            continue
        sym = str(r.get("symbol", ""))
        if r.get("exch_seg") == "NSE" and sym.endswith("-EQ") and r.get("token"):
            out[sym[:-3]] = str(r["token"])
    return out


class AngelProvider(MarketDataProvider):
    name = "angel"

    def __init__(self, api_key: Any, client_code: Any, pin: Any, totp_secret: Any, client: Optional[httpx.Client] = None,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self._key, self._code, self._pin, self._totp = api_key, client_code, pin, totp_secret
        self._client = client or httpx.Client(timeout=10)
        self._jwt: Optional[str] = None
        self._jwt_at = 0.0
        self._tokens: Dict[str, str] = {}
        self._lock = threading.Lock()
        self._tokens_lock = threading.Lock()
        self._throttles = {k: _Throttle(v, sleep=sleep) for k, v in MIN_INTERVAL.items()}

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
        self._throttles["login"].wait()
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

    def _post(self, endpoint: str, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.configured():
            raise ProviderNotConfigured("Angel credentials not set")
        for attempt in (1, 2):
            with self._lock:
                if not self._jwt or time.monotonic() - self._jwt_at > SESSION_TTL:
                    self._login()
            self._throttles[endpoint].wait()
            try:
                r = self._client.post(BASE + path, headers=self._headers(), json=payload)
            except httpx.HTTPError as e:
                raise ProviderError(f"angel network error: {e}") from e
            if r.status_code == 429 or (r.status_code == 403 and "rate" in r.text.lower()):
                raise ProviderError("angel rate limit reached")
            expired = r.status_code in (401, 403)
            body: dict[str, Any] = {}
            if not expired:
                if r.status_code >= 400:
                    raise ProviderError(f"angel HTTP {r.status_code}")
                try:
                    body = dict(r.json())
                except ValueError as e:
                    raise ProviderError("angel returned invalid JSON") from e
                expired = body.get("status") is False and body.get("errorcode") in TOKEN_ERRORS
            if expired:
                self._jwt = None  # log in again; retry once
                if attempt == 1:
                    continue
                raise ProviderError("angel session rejected")
            if body.get("status") is False:
                raise ProviderError(f"angel error: {body.get('message')}")
            return body
        raise ProviderError("angel session rejected")  # pragma: no cover

    def _load_tokens(self) -> None:
        with self._tokens_lock:
            if self._tokens:
                return
            try:
                r = self._client.get(SCRIP_MASTER_URL, timeout=60)
                r.raise_for_status()
            except httpx.HTTPError as e:
                raise ProviderError(f"angel scrip master unavailable: {e}") from e
            tokens = parse_scrip_master(r.text)
            if not tokens:
                raise ProviderError("angel scrip master returned no NSE equities")
            self._tokens = tokens
            logger.info("Angel scrip master loaded: %d NSE equities", len(tokens))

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
        body = self._post("quote", "/rest/secure/angelbroking/market/v1/quote/",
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
        rows: List[Any] = []
        for from_d, to_d in daily_windows(utcnow(), period_to_days(period)):
            body = self._post("candles", "/rest/secure/angelbroking/historical/v1/getCandleData", {
                "exchange": ex, "symboltoken": tok, "interval": "ONE_DAY",
                "fromdate": from_d.strftime("%Y-%m-%d 09:15"), "todate": to_d.strftime("%Y-%m-%d 15:30")})
            rows.extend(body.get("data") or [])
        df = candles_to_frame(rows)
        if df.empty:
            raise SymbolNotFound(f"no candles for {symbol}")
        return HistoryResult(df, self.name, df.index[-1].isoformat())


def daily_windows(end: datetime, days: int) -> List[tuple[datetime, datetime]]:
    """Split [end - days, end] into windows of at most MAX_DAILY_WINDOW days, oldest first."""
    out: List[tuple[datetime, datetime]] = []
    start = end - timedelta(days=days)
    while start < end:
        stop = min(start + timedelta(days=MAX_DAILY_WINDOW - 1), end)
        out.append((start, stop))
        start = stop + timedelta(days=1)
    return out or [(start, end)]
