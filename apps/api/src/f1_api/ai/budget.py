"""Hard daily cap on AI calls, shared by every api process through Redis."""

from datetime import UTC, datetime

from redis.asyncio import Redis


async def take(redis: Redis, limit: int) -> bool:
    """Count one call against today's (UTC) budget; False once the budget is spent."""
    key = f"ai:budget:{datetime.now(UTC).date().isoformat()}"
    used = int(await redis.incr(key))
    if used == 1:
        await redis.expire(key, 2 * 86400)
    return used <= limit
