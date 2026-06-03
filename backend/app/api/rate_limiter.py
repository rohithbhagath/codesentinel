"""
Redis Rate Limiter

Implements a sliding window rate limiter using Redis. If Redis is unavailable,
it defaults to failing open to keep the service operational.
"""

import os
import logging
import redis.asyncio as redis
from typing import Optional

logger = logging.getLogger("rate-limiter")


class RedisRateLimiter:
    """
    Tracks API request counts in Redis and returns whether a request exceeds configured limits.
    """
    def __init__(self) -> None:
        self.host = os.getenv("REDIS_HOST", "localhost")
        self.port = int(os.getenv("REDIS_PORT", 6379))
        self.db = int(os.getenv("REDIS_DB", 0))
        self.password = os.getenv("REDIS_PASSWORD") or None
        
        self.redis_client: Optional[redis.Redis] = None
        self._init_redis()

    def _init_redis(self) -> None:
        try:
            self.redis_client = redis.Redis(
                host=self.host,
                port=self.port,
                db=self.db,
                password=self.password,
                decode_responses=True,
                socket_timeout=1.0,
                socket_connect_timeout=1.0,
            )
        except Exception as e:
            logger.warning(f"Failed to initialize Redis client: {e}")
            self.redis_client = None

    async def is_rate_limited(self, key: str, limit: int, window_seconds: int) -> bool:
        """
        Increments request count for the key. Returns True if the limit is exceeded.
        """
        if not self.redis_client:
            return False
            
        try:
            # Check current limit
            current = await self.redis_client.get(key)
            if current is not None and int(current) >= limit:
                return True
                
            # Increment and set expire in a transaction
            async with self.redis_client.pipeline(transaction=True) as pipe:
                pipe.incr(key)
                pipe.expire(key, window_seconds)
                await pipe.execute()
                
            return False
        except Exception as e:
            logger.warning(f"Redis operation failed during rate-limit check: {e}. Failing open.")
            return False
            
    async def close(self) -> None:
        """Closes the Redis connection pool."""
        if self.redis_client:
            await self.redis_client.close()
