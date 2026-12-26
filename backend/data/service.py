"""MarketDataService: ordered failover across providers, per-provider circuit breakers, TTL cache."""
import logging
from dataclasses import asdict
from io import StringIO
from typing import Any, Callable, Dict, List, TypeVar

import pandas as pd

from .base import (
    DataUnavailable,
    EarningsDatesResult,
    FundamentalsResult,
    HistoryResult,
    MarketDataProvider,
    NotSupported,
    ProviderError,
    ProviderNotConfigured,
    Quote,
    StatementsResult,
    SymbolNotFound,
)
from .breaker import CircuitBreaker
from .cache import MemoryCache, dumps, loads

logger = logging.getLogger("investedge.data.service")

_T = TypeVar("_T")
QUOTE_TTL = 15
HISTORY_TTL = 900
FUNDAMENTALS_TTL = 6 * 3600


class MarketDataService:
    def __init__(self, providers: List[MarketDataProvider], cache: Any=None,
                 breaker_factory: Callable[[], CircuitBreaker] = CircuitBreaker) -> None:
        self.providers = providers
        self.cache = cache or MemoryCache()
        self._new_breaker = breaker_factory
        self.breakers: Dict[str, CircuitBreaker] = {p.name: breaker_factory() for p in providers}

    def status(self) -> List[dict[str, Any]]:
        return [{"name": p.name, "configured": p.configured(), "dev_only": p.dev_only,
                 "circuit": self.breakers[p.name].state} for p in self.providers]

    def _run(self, op: str, symbol: str, call: Callable[[MarketDataProvider], _T], own_breaker: bool = False) -> _T:
        attempts: List[Dict[str, str]] = []
        not_found = 0
        tried = 0
        for p in self.providers:
            if not p.configured():
                continue
            br = self.breakers.setdefault(f"{p.name}:{op}", self._new_breaker()) if own_breaker else self.breakers[p.name]
            if not br.allow():
                attempts.append({"provider": p.name, "error": "circuit open"})
                continue
            tried += 1
            try:
                result = call(p)
                br.record_success()
                return result
            except SymbolNotFound as e:
                br.record_success()  # the provider answered
                not_found += 1
                attempts.append({"provider": p.name, "error": f"not found: {e}"})
            except NotSupported as e:
                tried -= 1
                attempts.append({"provider": p.name, "error": str(e)})
            except ProviderNotConfigured as e:
                tried -= 1
                attempts.append({"provider": p.name, "error": str(e)})
            except ProviderError as e:
                br.record_failure()
                logger.warning("%s.%s(%s) failed: %s", p.name, op, symbol, e)
                attempts.append({"provider": p.name, "error": str(e)})
            except Exception as e:  # adapter bug: still must not take the request down
                br.record_failure()
                logger.exception("%s.%s(%s) crashed", p.name, op, symbol)
                attempts.append({"provider": p.name, "error": f"internal: {e}"})
        if tried and not_found == tried:
            raise SymbolNotFound(f"{symbol} not found by any provider")
        if not any(p.configured() for p in self.providers):
            raise DataUnavailable("no market-data provider is configured", attempts)
        raise DataUnavailable(f"{op} unavailable for {symbol}", attempts)

    def quote(self, symbol: str) -> Quote:
        key = f"q:{symbol}"
        hit = self.cache.get(key)
        if hit:
            return Quote(**loads(hit))
        q = self._run("quote", symbol, lambda p: p.quote(symbol))
        self.cache.set(key, dumps(q.to_dict()), QUOTE_TTL)
        return q

    def history(self, symbol: str, period: str = "3mo") -> HistoryResult:
        key = f"h:{symbol}:{period}"
        hit = self.cache.get(key)
        if hit:
            d = loads(hit)
            df = pd.read_json(StringIO(d["frame"]), orient="split")
            df.index = pd.DatetimeIndex(df.index)
            return HistoryResult(df, d["source"], d["as_of"])
        r = self._run("history", symbol, lambda p: p.history(symbol, period))
        if "close" in r.frame.columns and r.frame["close"].isna().any():
            # Providers sometimes add today's row before the close is known; a blank close is not a price.
            frame = r.frame[r.frame["close"].notna()]
            r = HistoryResult(frame, r.source, frame.index[-1].isoformat() if len(frame) else r.as_of)
        self.cache.set(key, dumps({"frame": r.frame.to_json(orient="split", date_format="iso"),
                                   "source": r.source, "as_of": r.as_of}), HISTORY_TTL)
        return r

    def earnings_dates(self, symbol: str) -> EarningsDatesResult:
        key = f"e:{symbol}"
        hit = self.cache.get(key)
        if hit:
            return EarningsDatesResult(**loads(hit))
        r = self._run("earnings_dates", symbol, lambda p: p.earnings_dates(symbol))
        self.cache.set(key, dumps({"dates": r.dates, "source": r.source, "as_of": r.as_of}), FUNDAMENTALS_TTL)
        return r

    def fundamentals(self, symbol: str) -> FundamentalsResult:
        key = f"f:{symbol}"
        hit = self.cache.get(key)
        if hit:
            return FundamentalsResult(**loads(hit))
        r = self._run("fundamentals", symbol, lambda p: p.fundamentals(symbol))
        self.cache.set(key, dumps({"info": r.info, "source": r.source, "as_of": r.as_of}, ), FUNDAMENTALS_TTL)
        return r

    def statements(self, symbol: str) -> StatementsResult:
        key = f"s:{symbol}"
        hit = self.cache.get(key)
        if hit:
            return StatementsResult(**loads(hit))
        # Own circuit breaker: a token that isn't allowed to read statements must not switch off live prices.
        r = self._run("statements", symbol, lambda p: p.statements(symbol), own_breaker=True)
        self.cache.set(key, dumps(asdict(r)), FUNDAMENTALS_TTL)
        return r
