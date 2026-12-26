"""Sliding-window rate limiting.

Backends: Redis (REDIS_URL; required in production) or a bounded in-memory
store for development. Limits are keyed by authenticated user id when
request.state.user_id is set, otherwise by client IP. X-Forwarded-For is only
trusted for the configured number of proxy hops (TRUSTED_PROXY_HOPS).
"""
import asyncio
import logging
import time
import uuid
from collections import deque
from typing import Any, Deque, Dict, Optional, Protocol, Tuple

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from config import get_settings

logger = logging.getLogger("investedge.ratelimit")

# path prefix -> (max requests per minute, tier name)
RATE_LIMIT_TIERS = {
    "/api/chat": (10, "very_high"),
    "/api/backtest/run": (10, "very_high_backtest"),
    "/api/news/synthesize": (10, "very_high"),
    "/api/v2/rag/ingest": (5, "very_high_rag_ingest"),
    "/api/v2/rag/query": (30, "medium_rag"),
    "/api/v2/agent/query": (20, "medium_agent"),
    "/api/v2/metrics": (60, "low"),
    "/api/portfolio/doctor": (15, "medium"),
    "/api/patterns": (30, "medium"),
    "/api/opportunity": (30, "medium"),
    "/api/radar": (30, "medium"),
    "/api/symbols/search": (120, "low"),
    "/api/funds/search": (120, "low"),
    "/api/portfolio": (30, "medium"),
    "/api/earnings/predict": (30, "medium"),
    "/api/market/regime": (60, "low"),
    "/api/market/nifty-history": (30, "medium_public"),
    "/api/backtest/strategies": (60, "low"),
    "/api/backtest/signal-evidence": (30, "low"),
}
DEFAULT_LIMIT = (60, "default_low")
WINDOW_SECONDS = 60.0

_PREFIXES_LONGEST_FIRST = sorted(RATE_LIMIT_TIERS, key=len, reverse=True)

HEAVY_SEMAPHORES = {
    "/api/backtest/run": asyncio.Semaphore(5),
}
_HEAVY_LONGEST_FIRST = sorted(HEAVY_SEMAPHORES, key=len, reverse=True)
SEMAPHORE_WAIT_SECONDS = 5.0

EXEMPT_PATHS = {"/", "/health", "/healthz", "/readyz", "/docs", "/openapi.json"}


def _matches(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix + "/")


def match_tier(path: str) -> Tuple[int, str]:
    for prefix in _PREFIXES_LONGEST_FIRST:
        if _matches(path, prefix):
            return RATE_LIMIT_TIERS[prefix]
    return DEFAULT_LIMIT


class RateLimitStore(Protocol):
    async def hit(self, key: str, limit: int, window: float) -> Tuple[bool, int]:
        """Record a request. Returns (is_limited, retry_after_seconds)."""


class InMemoryStore:
    def __init__(self, max_keys: int = 10_000, sweep_every: int = 500):
        self._data: Dict[str, Deque[float]] = {}
        self._lock = asyncio.Lock()
        self._max_keys = max_keys
        self._sweep_every = sweep_every
        self._calls = 0

    def _sweep(self, now: float, window: float) -> None:
        for k in [k for k, q in self._data.items() if not q or now - q[-1] >= window]:
            del self._data[k]
        while len(self._data) > self._max_keys:
            oldest = min(self._data, key=lambda k: self._data[k][-1])
            del self._data[oldest]

    async def hit(self, key: str, limit: int, window: float) -> Tuple[bool, int]:
        now = time.time()
        async with self._lock:
            self._calls += 1
            if self._calls % self._sweep_every == 0 or len(self._data) > self._max_keys:
                self._sweep(now, window)
            q = self._data.setdefault(key, deque())
            while q and now - q[0] >= window:
                q.popleft()
            if len(q) >= limit:
                return True, max(1, int(window - (now - q[0])) + 1)
            q.append(now)
            return False, 0


class RedisStore:
    def __init__(self, client: Any) -> None:
        self._r = client

    async def hit(self, key: str, limit: int, window: float) -> Tuple[bool, int]:
        now = time.time()
        rkey = f"rl:{key}"
        pipe = self._r.pipeline()
        pipe.zremrangebyscore(rkey, 0, now - window)
        pipe.zcard(rkey)
        pipe.zrange(rkey, 0, 0, withscores=True)
        _, count, oldest = await pipe.execute()
        if count >= limit:
            retry = int(window - (now - oldest[0][1])) + 1 if oldest else int(window)
            return True, max(1, retry)
        pipe = self._r.pipeline()
        pipe.zadd(rkey, {f"{now}:{uuid.uuid4().hex[:8]}": now})
        pipe.expire(rkey, int(window) + 1)
        await pipe.execute()
        return False, 0


class RateLimiter:
    def __init__(self, store: Optional[RateLimitStore] = None):
        self._store = store

    @property
    def store(self) -> RateLimitStore:
        if self._store is None:
            url = get_settings().redis_url
            if url:
                import redis.asyncio as aioredis
                self._store = RedisStore(aioredis.from_url(url))
            else:
                self._store = InMemoryStore()
        return self._store

    def reset(self, store: Optional[RateLimitStore] = None) -> None:
        self._store = store

    async def check(self, identity: str, path: str) -> Tuple[bool, int, str]:
        max_req, tier = match_tier(path)
        try:
            limited, retry = await self.store.hit(f"{identity}|{tier}", max_req, WINDOW_SECONDS)
        except Exception:
            logger.exception("Rate limit store failure; allowing request")
            return False, 0, tier
        return limited, retry, tier


limiter = RateLimiter()


def get_client_ip(request: Request) -> str:
    """Client IP, trusting X-Forwarded-For only for TRUSTED_PROXY_HOPS proxies.

    Each trusted proxy appends the address it saw, so the client is the entry
    `hops` positions from the right. With 0 hops the header is ignored.
    """
    hops = get_settings().trusted_proxy_hops
    forwarded = request.headers.get("X-Forwarded-For")
    if hops > 0 and forwarded:
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if len(parts) >= hops:
            return parts[-hops]
    return request.client.host if request.client else "unknown"


def get_identity(request: Request) -> str:
    user_id = getattr(request.state, "user_id", None)
    return f"user:{user_id}" if user_id else f"ip:{get_client_ip(request)}"


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Any) -> Any:
        path = request.url.path
        if path in EXEMPT_PATHS or path.startswith("/assets") or request.method == "OPTIONS":
            return await call_next(request)

        is_limited, retry_after, tier = await limiter.check(get_identity(request), path)
        if is_limited:
            return JSONResponse(
                status_code=429,
                content={
                    "detail": "Rate limit exceeded. Too many requests. Please wait before retrying.",
                    "tier": tier,
                    "retry_after_seconds": retry_after,
                },
                headers={"Retry-After": str(retry_after)},
            )

        sem = next((HEAVY_SEMAPHORES[p] for p in _HEAVY_LONGEST_FIRST if _matches(path, p)), None)
        if sem is None:
            return await call_next(request)
        try:
            await asyncio.wait_for(sem.acquire(), timeout=SEMAPHORE_WAIT_SECONDS)
        except asyncio.TimeoutError:
            return JSONResponse(
                status_code=429,
                content={"detail": "Server busy. Concurrency limit reached for heavy compute route."},
                headers={"Retry-After": "5"},
            )
        try:
            return await call_next(request)
        finally:
            sem.release()
