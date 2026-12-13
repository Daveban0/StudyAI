"""Асинхронный клиент Redis (кэш, rate limiting, квоты, блокировки)."""
from __future__ import annotations

import logging
from typing import Any

import redis.asyncio as aioredis

from app.core.config import settings

logger = logging.getLogger(__name__)

_redis: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    """Возвращает общий экземпляр асинхронного Redis-клиента (ленивая инициализация)."""
    global _redis
    if _redis is None:
        _redis = aioredis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=3,
            socket_timeout=3,
        )
    return _redis


async def ping_redis() -> bool:
    """Проверка доступности Redis (используется в healthcheck)."""
    try:
        return bool(await get_redis().ping())
    except Exception as exc:  # noqa: BLE001 — healthcheck не должен падать
        logger.warning("Redis недоступен: %s", type(exc).__name__)
        return False


async def close_redis() -> None:
    """Закрывает соединение при остановке приложения."""
    global _redis
    if _redis is not None:
        try:
            await _redis.aclose()
        except Exception:  # noqa: BLE001
            pass
        _redis = None


async def cache_get(key: str) -> str | None:
    try:
        return await get_redis().get(key)
    except Exception:  # noqa: BLE001 — кэш не должен ронять запрос
        return None


async def cache_set(key: str, value: str, ttl_seconds: int) -> None:
    try:
        await get_redis().set(key, value, ex=ttl_seconds)
    except Exception:  # noqa: BLE001
        pass


async def cache_delete(*keys: str) -> None:
    try:
        if keys:
            await get_redis().delete(*keys)
    except Exception:  # noqa: BLE001
        pass


async def incr_with_ttl(key: str, ttl_seconds: int) -> int:
    """Инкремент счётчика с TTL (для rate limiting/квот).

    Первый инкремент устанавливает TTL; возвращает новое значение.
    При недоступности Redis возвращает 0 (лимит не применяется,
    чтобы сбой Redis не блокировал пользователей).
    """
    try:
        r = get_redis()
        value = await r.incr(key)
        if value == 1:
            await r.expire(key, ttl_seconds)
        return value
    except Exception:  # noqa: BLE001
        logger.warning("Redis недоступен — лимит %s пропущен", key)
        return 0


async def redis_info() -> dict[str, Any]:
    """Краткая информация о Redis для админ-панели (без секретов)."""
    try:
        r = get_redis()
        info = await r.info()
        return {
            "status": "ok",
            "redis_version": info.get("redis_version"),
            "used_memory_human": info.get("used_memory_human"),
            "connected_clients": info.get("connected_clients"),
        }
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "detail": type(exc).__name__}
