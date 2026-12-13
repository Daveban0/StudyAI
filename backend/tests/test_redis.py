"""Тесты Redis-хелперов (rate limiting/квоты/кэш) на fakeredis."""
from __future__ import annotations

from app.core.redis import cache_delete, cache_get, cache_set, incr_with_ttl


async def test_incr_with_ttl_counters(fake_redis) -> None:
    assert await incr_with_ttl("rl:user:1:hour", 3600) == 1
    assert await incr_with_ttl("rl:user:1:hour", 3600) == 2
    assert await incr_with_ttl("rl:user:1:hour", 3600) == 3

    ttl = await fake_redis.ttl("rl:user:1:hour")
    assert 0 < ttl <= 3600  # TTL установлен на первом инкременте


async def test_cache_set_get_delete(fake_redis) -> None:
    await cache_set("cache:key", "value", 60)
    assert await cache_get("cache:key") == "value"

    await cache_delete("cache:key")
    assert await cache_get("cache:key") is None


async def test_daily_and_hourly_limits_are_independent(fake_redis) -> None:
    # Дневной и часовой счётчики — независимые ключи
    for _ in range(5):
        await incr_with_ttl("ai:daily:1:2026-12-13", 86400)
    for _ in range(3):
        await incr_with_ttl("ai:hourly:1:13", 3600)

    daily = int(await fake_redis.get("ai:daily:1:2026-12-13") or 0)
    hourly = int(await fake_redis.get("ai:hourly:1:13") or 0)
    assert daily == 5
    assert hourly == 3
