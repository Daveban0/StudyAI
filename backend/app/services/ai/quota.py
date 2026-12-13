"""Квоты ИИ-запросов: дневные/часовые лимиты через Redis.

Лимиты одинаковы для всех пользователей и не зависят от оплаты
(платных тарифов в проекте нет). Приоритет значений:
system_settings (БД, админка) → переменные окружения.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings as app_settings
from app.core.exceptions import AIQuotaExceededError
from app.core.redis import incr_with_ttl
from app.database.repositories import SystemSettingRepository

logger = logging.getLogger(__name__)


async def get_limit(session: AsyncSession, key: str, default: int) -> int:
    """Лимит из system_settings (БД) или значение из .env."""
    try:
        value = await SystemSettingRepository(session).get(key, default=default)
        return int(value)
    except Exception:  # noqa: BLE001
        return default


async def check_and_count_ai_request(session: AsyncSession, user_id: int) -> None:
    """Проверяет и инкрементирует квоты. Кидает AIQuotaExceededError."""
    now = datetime.now(timezone.utc)
    daily_limit = await get_limit(
        session, "ai_daily_limit", app_settings.AI_DAILY_LIMIT_PER_USER
    )
    hourly_limit = await get_limit(
        session, "ai_hourly_limit", app_settings.AI_HOURLY_LIMIT_PER_USER
    )

    day_key = f"ai:daily:{user_id}:{now.strftime('%Y-%m-%d')}"
    hour_key = f"ai:hourly:{user_id}:{now.strftime('%Y-%m-%d-%H')}"

    daily_count = await incr_with_ttl(day_key, ttl_seconds=48 * 3600)
    if daily_count > daily_limit:
        raise AIQuotaExceededError(
            f"Дневной лимит запросов к ИИ ({daily_limit}) исчерпан. "
            "Попробуйте завтра."
        )

    hourly_count = await incr_with_ttl(hour_key, ttl_seconds=2 * 3600)
    if hourly_count > hourly_limit:
        raise AIQuotaExceededError(
            f"Часовой лимит запросов к ИИ ({hourly_limit}) исчерпан. "
            "Подождите до конца часа."
        )


async def record_ai_usage(
    session: AsyncSession,
    user_id: int,
    *,
    tokens: int = 0,
    feature: str = "chat",
) -> None:
    """Учёт использования в usage_statistics (для статистики и админки)."""
    from app.database.models import UsageStatistic
    from sqlalchemy import select

    today = datetime.now(timezone.utc).date()
    row = (
        await session.execute(
            select(UsageStatistic).where(
                UsageStatistic.user_id == user_id,
                UsageStatistic.date == today,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = UsageStatistic(
            user_id=user_id, date=today, ai_requests=0, ai_tokens=0
        )
        session.add(row)
    row.ai_requests = (row.ai_requests or 0) + 1
    row.ai_tokens = (row.ai_tokens or 0) + max(tokens, 0)
    counters = dict(row.feature_counters or {})
    counters[feature] = int(counters.get(feature, 0)) + 1
    row.feature_counters = counters
    await session.flush()
