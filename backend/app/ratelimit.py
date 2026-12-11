"""In-memory rate limits. Enough for one web process; counters reset on restart."""

import math
import time

from fastapi import HTTPException, Request
from limits import parse
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter

_storage = MemoryStorage()
_limiter = MovingWindowRateLimiter(_storage)


def check(limit: str, *key: str) -> None:
    """Count one attempt for this key and raise 429 once the limit is used up."""
    item = parse(limit)
    if not _limiter.hit(item, *key):
        wait = _limiter.get_window_stats(item, *key).reset_time - time.time()
        raise HTTPException(
            429,
            "Too many attempts. Please wait and try again.",
            headers={"Retry-After": str(max(1, math.ceil(wait)))},
        )


def client_address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def reset() -> None:
    _storage.reset()
