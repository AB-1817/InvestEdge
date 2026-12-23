"""Per-user daily LLM token budget. Redis when REDIS_URL is set, bounded in-memory otherwise."""
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException

from config import get_settings


def _day() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d")


def seconds_until_reset() -> int:
    now = datetime.now(timezone.utc)
    nxt = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1, int((nxt - now).total_seconds()))


class MemoryCounter:
    def __init__(self, max_keys: int = 50_000):
        self._d: Dict[str, int] = {}
        self._lock = threading.Lock()
        self._max = max_keys

    def incr(self, key: str, n: int) -> int:
        with self._lock:
            if key not in self._d and len(self._d) >= self._max:
                today = _day()
                self._d = {k: v for k, v in self._d.items() if k.endswith(today)}
            self._d[key] = self._d.get(key, 0) + n
            return self._d[key]

    def get(self, key: str) -> int:
        return self._d.get(key, 0)


class RedisCounter:
    def __init__(self, client: Any) -> None:
        self._r = client

    def incr(self, key: str, n: int) -> int:
        pipe = self._r.pipeline()
        pipe.incrby(key, n)
        pipe.expire(key, 2 * 86400)
        return int(pipe.execute()[0])

    def get(self, key: str) -> int:
        return int(self._r.get(key) or 0)


class LLMBudget:
    def __init__(self, counter: Any, limit: int) -> None:
        self.counter, self.limit = counter, limit

    def _key(self, user_id: str) -> str:
        return f"llmbudget:{user_id}:{_day()}"

    async def reserve(self, user_id: str, tokens: int) -> None:
        total = self.counter.incr(self._key(user_id), tokens)
        if total > self.limit:
            self.counter.incr(self._key(user_id), -tokens)
            raise HTTPException(429, detail={
                "detail": "Daily AI usage limit reached. It resets at 00:00 UTC.",
                "limit": self.limit, "used": self.used(user_id),
                "retry_after_seconds": seconds_until_reset()},
                headers={"Retry-After": str(seconds_until_reset())})

    def settle(self, user_id: str, estimated: int, actual: int) -> None:
        """Replace an estimate with measured usage."""
        delta = actual - estimated
        if delta:
            self.counter.incr(self._key(user_id), delta)

    def used(self, user_id: str) -> int:
        return int(self.counter.get(self._key(user_id)))


_budget: Optional[LLMBudget] = None


def get_budget() -> LLMBudget:
    global _budget
    if _budget is None:
        s = get_settings()
        counter: MemoryCounter | RedisCounter
        if s.redis_url:
            import redis
            counter = RedisCounter(redis.Redis.from_url(s.redis_url))
        else:
            counter = MemoryCounter()
        _budget = LLMBudget(counter, s.daily_llm_token_budget)
    return _budget


def set_budget(b: Optional[LLMBudget]) -> None:
    global _budget
    _budget = b
