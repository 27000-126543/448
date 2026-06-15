import json
from typing import Any, Optional
import redis.asyncio as aioredis
from app.core.config import settings


class RedisClient:
    _instance: Optional["RedisClient"] = None

    def __init__(self):
        self.redis = aioredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
            max_connections=100,
        )

    @classmethod
    async def get_instance(cls) -> "RedisClient":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def get(self, key: str) -> Optional[Any]:
        data = await self.redis.get(key)
        if data:
            try:
                return json.loads(data)
            except (json.JSONDecodeError, TypeError):
                return data
        return None

    async def set(self, key: str, value: Any, ttl: int = settings.CACHE_TTL) -> None:
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        await self.redis.setex(key, ttl, value)

    async def delete(self, key: str) -> None:
        await self.redis.delete(key)

    async def publish(self, channel: str, message: Any) -> None:
        if isinstance(message, (dict, list)):
            message = json.dumps(message, ensure_ascii=False)
        await self.redis.publish(channel, message)

    async def incr(self, key: str, amount: int = 1) -> int:
        return await self.redis.incrby(key, amount)

    async def acquire_lock(self, lock_key: str, timeout: int = 30) -> bool:
        return await self.redis.set(lock_key, "1", nx=True, ex=timeout)

    async def release_lock(self, lock_key: str) -> None:
        await self.redis.delete(lock_key)

    async def close(self) -> None:
        await self.redis.close()


redis_client: Optional[RedisClient] = None


async def init_redis() -> None:
    global redis_client
    redis_client = await RedisClient.get_instance()


async def get_redis() -> RedisClient:
    global redis_client
    if redis_client is None:
        await init_redis()
    return redis_client
