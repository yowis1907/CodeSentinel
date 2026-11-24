"""Fixed-window rate limiting in Redis/Valkey (T-WEB-2, T-WEB-7).

Fails closed: if the store is unreachable the request is refused, because a
silently disabled limiter would remove brute-force protection.
"""

import hashlib
import logging
from dataclasses import dataclass
from functools import lru_cache

import redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Limit:
    count: int
    window_s: int

    @classmethod
    def parse(cls, spec: str) -> "Limit":
        count, window = spec.split("/", 1)
        limit = cls(int(count), int(window))
        if limit.count < 1 or limit.window_s < 1:
            raise ValueError(f"Invalid rate limit: {spec}")
        return limit


class RateLimitExceededError(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__("rate limit exceeded")
        self.retry_after = retry_after


class RateLimiterUnavailableError(Exception):
    pass


def hashed(identifier: str) -> str:
    """Keys never contain raw emails or other personal data."""
    return hashlib.sha256(identifier.encode()).hexdigest()[:32]


class RateLimiter:
    def __init__(self, client: redis.Redis, prefix: str = "rl") -> None:
        self._redis = client
        self._prefix = prefix

    def hit(self, scope: str, identifier: str, limit: Limit) -> None:
        """Count one request; raise RateLimitExceededError when over the limit."""
        key = f"{self._prefix}:{scope}:{identifier}"
        try:
            pipe = self._redis.pipeline(transaction=True)
            pipe.incr(key)
            pipe.expire(key, limit.window_s, nx=True)
            pipe.ttl(key)
            count, _, ttl = pipe.execute()
        except redis.RedisError as exc:
            logger.error("rate limiter unavailable", extra={"error": type(exc).__name__})
            raise RateLimiterUnavailableError from exc
        if int(count) > limit.count:
            raise RateLimitExceededError(retry_after=max(int(ttl), 1))


@lru_cache
def get_rate_limiter() -> RateLimiter:
    url = get_settings().redis_url.get_secret_value()
    client = redis.Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2)
    return RateLimiter(client)
