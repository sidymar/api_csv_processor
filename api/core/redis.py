import redis.asyncio as redis
import json
from typing import Optional, Dict, Any
import logging

from api.config import settings

logger = logging.getLogger(__name__)

class RedisManager:
    """Redis connection manager"""

    def __init__(self):
        self.redis_client: Optional[redis.Redis] = None
        self.pubsub = None

    async def connect(self):
        """Initialize Redis connection"""
        try:
            self.redis_client = redis.Redis(
                host=settings.REDIS_HOST,
                port=settings.REDIS_PORT,
                password=settings.REDIS_PASSWORD if settings.REDIS_PASSWORD else None,
                decode_responses=True,
                retry_on_timeout=True,
                socket_keepalive=True,
                socket_keepalive_options={}
            )

            # Test connection
            await self.redis_client.ping()
            logger.info("Redis connection established")

        except Exception as e:
            logger.error(f"Error connecting to Redis: {str(e)}")
            raise

    async def disconnect(self):
        """Close Redis connection"""
        if self.redis_client:
            await self.redis_client.close()
            logger.info("Redis connection closed")

    async def set_job_status(self, job_id: str, status_data: Dict[str, Any], ttl: int = 86400):
        """Set job status with expiration

        Args:
            job_id (str): The ID of the ingestion job.
            status_data (Dict[str, Any]): The status data to set.
            ttl (int): The time to live for the job status.
        """
        if not self.redis_client:
            raise Exception("Redis not connected")

        key = f"job_status:{job_id}"
        value = json.dumps(status_data)
        await self.redis_client.setex(key, ttl, value)

    async def get_job_status(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get job status

        Args:
            job_id (str): The ID of the ingestion job.

        Returns:
            Optional[Dict[str, Any]]: The job status.
        """
        if not self.redis_client:
            raise Exception("Redis not connected")

        key = f"job_status:{job_id}"
        value = await self.redis_client.get(key)

        if value:
            return json.loads(value)
        return None

    async def publish_job_update(self, job_id: str, update_data: Dict[str, Any]):
        """Publish job update to channel

        Args:
            job_id (str): The ID of the ingestion job.
            update_data (Dict[str, Any]): The update data to publish.
        """
        if not self.redis_client:
            raise Exception("Redis not connected")

        channel = f"job_updates:{job_id}"
        message = json.dumps(update_data)
        await self.redis_client.publish(channel, message)

    async def subscribe_to_job_updates(self, job_id: str):
        """Subscribe to job updates

        Args:
            job_id (str): The ID of the ingestion job.
        """
        if not self.redis_client:
            raise Exception("Redis not connected")

        channel = f"job_updates:{job_id}"
        pubsub = self.redis_client.pubsub()
        await pubsub.subscribe(channel)

        try:
            async for message in pubsub.listen():
                if message['type'] == 'message':
                    yield json.loads(message['data'])
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.close()

    async def cache_analytics_result(self, key: str, data: Dict[str, Any], ttl: int = 3600):
        """Cache analytics result

        Args:
            key (str): The key to cache the analytics result.
            data (Dict[str, Any]): The data to cache.
            ttl (int): The time to live for the cached result.
        """
        if not self.redis_client:
            return  # Graceful degradation if Redis is not available

        try:
            cache_key = f"analytics:{key}"
            value = json.dumps(data)
            await self.redis_client.setex(cache_key, ttl, value)
        except Exception as e:
            logger.warning(f"Failed to cache analytics result: {str(e)}")

    async def get_cached_analytics_result(self, key: str) -> Optional[Dict[str, Any]]:
        """Get cached analytics result

        Args:
            key (str): The key to get the cached analytics result.

        Returns:
            Optional[Dict[str, Any]]: The cached analytics result.
        """
        if not self.redis_client:
            return None

        try:
            cache_key = f"analytics:{key}"
            value = await self.redis_client.get(cache_key)

            if value:
                return json.loads(value)
        except Exception as e:
            logger.warning(f"Failed to get cached analytics result: {str(e)}")

        return None

# Global Redis manager instance
redis_manager = RedisManager()

async def init_redis():
    """Initialize Redis connection"""
    await redis_manager.connect()

async def get_redis() -> RedisManager:
    """Get Redis manager instance

    Returns:
        RedisManager: The Redis manager instance.
    """
    return redis_manager