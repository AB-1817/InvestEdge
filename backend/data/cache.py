"""Small TTL cache for provider results: Redis when REDIS_URL is set, bounded in-memory otherwise."""
import json
import logging
import time
from collections import OrderedDict
from typing import Any, Callable, Optional

logger = logging.getLogger("investedge.data.cache")


class MemoryCache:
    def __init__(self, max_items: int = 2000, clock: Callable[[], float] = time.monotonic):
        self._d: OrderedDict[str, tuple[float, str]] = OrderedDict()
        self._max = max_items
        self._clock = clock

    def get(self, key: str) -> Optional[str]:
        item = self._d.get(key)
        if not item:
            return None
        if item[0] < self._clock():
            self._d.pop(key, None)
            return None
        self._d.move_to_end(key)
        return item[1]

    def set(self, key: str, value: str, ttl: float) -> None:
        self._d[key] = (self._clock() + ttl, value)
        self._d.move_to_end(key)
        while len(self._d) > self._max:
            self._d.popitem(last=False)


class RedisCache:
    def __init__(self, client: Any, prefix: str = "md:"):
        self._r = client
        self._prefix = prefix

    def get(self, key: str) -> Optional[str]:
        try:
            v = self._r.get(self._prefix + key)
            return v.decode() if isinstance(v, bytes) else v
        except Exception:
            logger.exception("Redis cache read failed; treating as miss")
            return None

    def set(self, key: str, value: str, ttl: float) -> None:
        try:
            self._r.set(self._prefix + key, value, ex=max(1, int(ttl)))
        except Exception:
            logger.exception("Redis cache write failed")


def build_cache(redis_url: Optional[str]) -> Any:
    if redis_url:
        import redis
        return RedisCache(redis.Redis.from_url(redis_url))
    return MemoryCache()


def dumps(obj: Any) -> str:
    return json.dumps(obj, separators=(",", ":"))


loads = json.loads
