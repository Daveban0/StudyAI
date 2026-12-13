"""Задачи планировщика (APScheduler): напоминания и пропущенные события.

Работают после перезапуска: состояние хранится в БД (is_sent),
поэтому после простоя выполняется catch-up сразу при старте.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select

from app.database.models import Notification, Reminder, Schedule
from app.database.session import get_session_factory
from app.services.schedule.service import MISSED_GRACE_MINUTES

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler(timezone="UTC")
CATCHUP_TASKS: set[asyncio.Task] = set()


async def process_due_work() -> int:
    """Отправляет наступившие напоминания и помечает пропущенные события.

    Идемпотентно: повторный запуск не дублирует уведомления.
    Возвращает количество созданных уведомлений.
    """
    now = datetime.now(timezone.utc)
    created = 0
    async with get_session_factory()() as session:
        # 1) Напоминания, время которых наступило
        result = await session.execute(
            select(Reminder).where(
                Reminder.is_sent.is_(False),
                Reminder.remind_at <= now,
            )
        )
        for reminder in result.scalars().all():
            session.add(
                Notification(
                    user_id=reminder.user_id,
                    title="Напоминание ⏰",
                    body=reminder.message,
                    kind="reminder",
                    link="/app/schedule" if reminder.schedule_id else None,
                )
            )
            reminder.is_sent = True
            reminder.sent_at = now
            created += 1

        # 2) Пропущенные события (не отмеченные выполненным) — одно уведомление
        cutoff = now - timedelta(minutes=MISSED_GRACE_MINUTES)
        result = await session.execute(
            select(Schedule).where(
                Schedule.is_completed.is_(False),
                Schedule.start_at < cutoff,
            )
        )
        for item in result.scalars().all():
            title = f"Пропущено: {item.title[:150]}"
            exists = await session.execute(
                select(Notification.id).where(
                    Notification.user_id == item.user_id,
                    Notification.title == title,
                ).limit(1)
            )
            if exists.first() is None:
                session.add(
                    Notification(
                        user_id=item.user_id,
                        title=title,
                        body=(
                            "Событие из расписания не отмечено выполненным. "
                            "Отметьте, если оно всё-таки состоялось."
                        ),
                        kind="warning",
                        link="/app/schedule",
                    )
                )
                created += 1

        await session.commit()
    if created:
        logger.info("Планировщик создал %s уведомлений", created)
    return created


def start_scheduler() -> None:
    """Запускает планировщик (вызывается из lifespan)."""
    if scheduler.running:
        return
    scheduler.add_job(
        process_due_work,
        trigger=IntervalTrigger(minutes=1),
        id="due-work",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=60,
    )
    scheduler.start()
    # Catch-up после простоя — отдельной задачей, не блокируя старт
    task = asyncio.create_task(process_due_work())
    CATCHUP_TASKS.add(task)
    task.add_done_callback(CATCHUP_TASKS.discard)
    logger.info("Планировщик запущен (интервал %s сек)", 60)


def stop_scheduler() -> None:
    """Останавливает планировщик (вызывается из lifespan)."""
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Планировщик остановлен")
