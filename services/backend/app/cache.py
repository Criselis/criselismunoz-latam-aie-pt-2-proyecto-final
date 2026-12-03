"""
In-process TTL cache for expensive, shared read endpoints (CACHING_REPORT.md).

What goes in here
-----------------
Only responses that are identical for every authenticated staff member
(inventory catalogue, order history, incident metrics). Nothing keyed by user,
token or session is ever stored: the auth dependency still runs on every
request *before* the cache is consulted, so a cached body is never served to an
unauthenticated caller, and no per-user body can leak through a shared key.

How it is used
--------------
    body = cache.get_or_set("inventory:products", ttl=60, factory=build_json)
    response.headers["X-Cache"] = "HIT" | "MISS"

Values are the final JSON bytes, so a HIT skips the database *and* the
Pydantic serialization. Writes call `cache.invalidate("inventory:")`.

Scope / caveat
--------------
The store lives in the process memory. The API runs as a single uvicorn
process (Dockerfile / docker-compose), so every request sees the same store
and invalidation is immediate. With several workers or replicas each one would
keep its own copy and an invalidation would only clear one of them; the next
step then is a shared store (Redis) with the same keys and TTLs.
"""

import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable

from fastapi import Response
from pydantic import TypeAdapter


@dataclass
class _Entry:
    value: bytes
    expires_at: float


class TTLCache:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._store: dict[str, _Entry] = {}
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> bytes | None:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            if entry.expires_at <= self._clock():
                del self._store[key]
                return None
            return entry.value

    def set(self, key: str, value: bytes, ttl: float) -> None:
        with self._lock:
            self._store[key] = _Entry(value, self._clock() + ttl)

    def get_or_set(self, key: str, ttl: float, factory: Callable[[], bytes]) -> tuple[bytes, bool]:
        """Return (value, hit). On a miss the factory runs outside the lock."""
        cached = self.get(key)
        if cached is not None:
            with self._lock:
                self.hits += 1
            return cached, True
        value = factory()
        self.set(key, value, ttl)
        with self._lock:
            self.misses += 1
        return value, False

    def invalidate(self, prefix: str) -> int:
        """Drop every key that starts with `prefix`. Returns how many were dropped."""
        with self._lock:
            keys = [k for k in self._store if k.startswith(prefix)]
            for k in keys:
                del self._store[k]
            return len(keys)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self.hits = self.misses = 0


cache = TTLCache()

# ── Keys and TTLs (one place, so the report and the code agree) ─────
INVENTORY_PREFIX = "inventory:"
PRODUCTS_KEY = "inventory:products"
ORDERS_KEY = "inventory:orders:{product_id}"
INVENTORY_TTL = 60

INCIDENTS_PREFIX = "incidents:"
INCIDENTS_SUMMARY_KEY = "incidents:summary"
INCIDENTS_SUMMARY_TTL = 30


@lru_cache(maxsize=None)
def _adapter(response_type: type) -> TypeAdapter:
    return TypeAdapter(response_type)


def cached_json(
    response_type: type,
    key: str,
    ttl: float,
    build: Callable[[], object],
) -> Response:
    """
    Serve `build()` serialized as `response_type` through the cache.

    `response_type` is the route's response_model, so the cached bytes follow
    exactly the same contract as an uncached response.
    """
    adapter = _adapter(response_type)
    body, hit = cache.get_or_set(key, ttl, lambda: adapter.dump_json(build()))
    return Response(
        content=body,
        media_type="application/json",
        headers={"X-Cache": "HIT" if hit else "MISS", "Cache-Control": "private, no-store"},
    )
