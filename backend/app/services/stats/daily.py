"""Инкрементальный учёт дневной активности (usage_statistics).

Одна строка на пользователя в сутки. Используется сервисами конспектов,
тестов и обучения, чтобы статистика отражала реальные действия,
а не только запросы к ИИ. Коммит выполняет вызывающий сервис.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import UsageStatistic


async def bump_usage(
    session: AsyncSession,
    user_id: int,
    *,
    notes_created: int = 0,
    tests_passed: int = 0,
    tasks_solved: int = 0,
) -> UsageStatistic:
    """Увеличивает счётчики за сегодня (строка создаётся при необходимости)."""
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
            user_id=user_id,
            date=today,
            study_seconds=0,
            ai_requests=0,
            ai_tokens=0,
            tests_passed=0,
            tasks_solved=0,
            notes_created=0,
        )
        session.add(row)
    if notes_created:
        row.notes_created = (row.notes_created or 0) + notes_created
    if tests_passed:
        row.tests_passed = (row.tests_passed or 0) + tests_passed
    if tasks_solved:
        row.tasks_solved = (row.tasks_solved or 0) + tasks_solved
    await session.flush()
    return row
