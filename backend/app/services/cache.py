"""Small key/value cache with TTL. Memory by default; Redis when `XENMETA_REDIS_URL` is set so all instances
share it. Values must be JSON-serialisable. Invalidate on writes — never cache secrets."""

import json
import threading
import time
from collections.abc import Callable
from typing import Any, TypeVar

T = TypeVar("T")
PREFIX = "xenmeta:cache:"


class Cache:
    def get(self, key: str) -> Any | None:
        raise NotImplementedError

    def set(self, key: str, value: Any, ttl: float) -> None:
        raise NotImplementedError

    def delete(self, *keys: str) -> None:
        raise NotImplementedError

    def incr(self, key: str, ttl: float) -> int:
        """Atomically increment a counter; the TTL starts with the first hit (fixed window)."""
        raise NotImplementedError

    def get_or_set(self, key: str, factory: Callable[[], T], ttl: float) -> T:
        hit = self.get(key)
        if hit is not None:
            return hit
        value = factory()
        self.set(key, value, ttl)
        return value


class MemoryCache(Cache):
    def __init__(self) -> None:
        self._data: dict[str, tuple[float, str]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return None
            expires, raw = item
            if expires < time.monotonic():
                del self._data[key]
                return None
        return json.loads(raw)

    def set(self, key: str, value: Any, ttl: float) -> None:
        with self._lock:
            self._data[key] = (time.monotonic() + ttl, json.dumps(value))

    def delete(self, *keys: str) -> None:
        with self._lock:
            for k in keys:
                self._data.pop(k, None)

    def incr(self, key: str, ttl: float) -> int:
        with self._lock:
            now = time.monotonic()
            item = self._data.get(key)
            if item is None or item[0] < now:
                count, expires = 1, now + ttl
            else:
                count, expires = int(item[1]) + 1, item[0]
            self._data[key] = (expires, str(count))
            return count


class RedisCache(Cache):
    def __init__(self, url: str) -> None:
        import redis

        self._r = redis.Redis.from_url(url)

    def get(self, key: str) -> Any | None:
        raw = self._r.get(PREFIX + key)
        return json.loads(raw) if raw is not None else None

    def set(self, key: str, value: Any, ttl: float) -> None:
        self._r.set(PREFIX + key, json.dumps(value), px=int(ttl * 1000))

    def delete(self, *keys: str) -> None:
        if keys:
            self._r.delete(*(PREFIX + k for k in keys))

    def incr(self, key: str, ttl: float) -> int:
        k = PREFIX + key
        pipe = self._r.pipeline()
        pipe.incr(k)
        pipe.expire(k, int(ttl) or 1, nx=True)
        return int(pipe.execute()[0])


cache: Cache = MemoryCache()


def configure(redis_url: str) -> Cache:
    global cache
    cache = RedisCache(redis_url) if redis_url else MemoryCache()
    return cache


def get_cache() -> Cache:
    return cache
