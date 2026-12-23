import time

import redis.asyncio as redis

from app.core.config import get_settings

settings = get_settings()

_redis: redis.Redis | None = None


def get_redis() -> redis.Redis:
    global _redis
    if _redis is None:
        _redis = redis.from_url(settings.redis_url, decode_responses=True)
    return _redis


class RateLimiter:
    """Fixed-window counter, not a true token bucket — simpler to reason
    about and cheap in Redis (one INCR + one EXPIRE per request). A token
    bucket would smooth bursts better; fixed-window is the right tradeoff
    for an MVP because the failure mode (a client can burst up to 2x the
    limit right at a window boundary) is acceptable at current scale.
    """

    def __init__(self, limit: int, window_seconds: int):
        self._limit = limit
        self._window = window_seconds

    async def allow(self, key: str) -> bool:
        r = get_redis()
        bucket = f"ratelimit:{key}:{int(time.time()) // self._window}"
        count = await r.incr(bucket)
        if count == 1:
            await r.expire(bucket, self._window)
        return count <= self._limit
