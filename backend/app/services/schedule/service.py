"""Сервис расписания: события, напоминания, центр уведомлений."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ValidationAppError
from app.database.models import Notification, Reminder, Schedule, User
from app.schemas.schedule import ScheduleOut

logger = logging.getLogger(__name__)

MISSED_GRACE_MINUTES = 5


def derive_status(item: Schedule, now: datetime | None = None) -> str:
    """planned | done | missed — производный статус без миграции."""
    if item.is_completed:
        return "done"
    now = now or datetime.now(timezone.utc)
    start = item.start_at
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    return "missed" if start < now else "planned"


def to_out(item: Schedule, now: datetime | None = None) -> ScheduleOut:
    return ScheduleOut(
        id=item.id,
        title=item.title,
        kind=item.kind,
        subject=item.subject,
        start_at=item.start_at,
        end_at=item.end_at,
        notes=item.notes,
        is_completed=item.is_completed,
        status=derive_status(item, now),
        reminders=[
            {
                "id": r.id,
                "schedule_id": r.schedule_id,
                "remind_at": r.remind_at,
                "message": r.message,
                "is_sent": r.is_sent,
            }
            for r in sorted(item.reminders, key=lambda x: x.remind_at)
        ],
        created_at=item.created_at,
    )


class ScheduleService:
    def __init__(self, session: AsyncSession, user: User) -> None:
        self.session = session
        self.user = user

    # ---------------- события ----------------
    async def list_items(
        self, start: datetime | None, end: datetime | None
    ) -> list[Schedule]:
        stmt = select(Schedule).where(Schedule.user_id == self.user.id)
        if start:
            stmt = stmt.where(Schedule.start_at >= start)
        if end:
            stmt = stmt.where(Schedule.start_at <= end)
        stmt = stmt.order_by(Schedule.start_at.asc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_item(self, item_id: int) -> Schedule:
        result = await self.session.execute(
            select(Schedule).where(
                Schedule.id == item_id, Schedule.user_id == self.user.id
            )
        )
        item = result.scalar_one_or_none()
        if item is None:
            raise NotFoundError("Событие не найдено.")
        return item

    async def create_item(
        self,
        *,
        title: str,
        kind: str,
        subject: str | None,
        start_at: datetime,
        end_at: datetime | None,
        notes: str | None,
        reminder_at: datetime | None,
        reminder_message: str | None,
    ) -> Schedule:
        if end_at and end_at < start_at:
            raise ValidationAppError("Время окончания раньше начала.")
        item = Schedule(
            user_id=self.user.id,
            title=title.strip(),
            kind=kind,
            subject=subject,
            start_at=start_at,
            end_at=end_at,
            notes=notes,
        )
        self.session.add(item)
        await self.session.flush()

        if reminder_at:
            if reminder_at > start_at:
                raise ValidationAppError(
                    "Напоминание не может быть позже начала события."
                )
            self.session.add(
                Reminder(
                    user_id=self.user.id,
                    schedule_id=item.id,
                    remind_at=reminder_at,
                    message=(reminder_message or f"Напоминание: {title}")[:500],
                )
            )
        await self.session.flush()
        await self.session.refresh(item, attribute_names=["reminders"])
        return item

    async def update_item(self, item_id: int, **fields) -> Schedule:  # type: ignore[no-untyped-def]
        item = await self.get_item(item_id)
        for key, value in fields.items():
            if value is not None:
                setattr(item, key, value)
        if item.end_at and item.end_at < item.start_at:
            raise ValidationAppError("Время окончания раньше начала.")
        await self.session.flush()
        await self.session.refresh(item, attribute_names=["reminders"])
        return item

    async def set_completed(self, item_id: int, completed: bool) -> Schedule:
        item = await self.get_item(item_id)
        item.is_completed = completed
        await self.session.flush()
        await self.session.refresh(item, attribute_names=["reminders"])
        return item

    async def delete_item(self, item_id: int) -> None:
        item = await self.get_item(item_id)
        # reminders: cascade="all, delete-orphan" + passive_deletes
        await self.session.delete(item)
        await self.session.flush()

    # ---------------- напоминания ----------------
    async def list_reminders(self) -> list[Reminder]:
        result = await self.session.execute(
            select(Reminder)
            .where(Reminder.user_id == self.user.id)
            .order_by(Reminder.remind_at.asc())
        )
        return list(result.scalars().all())

    async def add_reminder(
        self, *, remind_at: datetime, message: str, schedule_id: int | None
    ) -> Reminder:
        if schedule_id is not None:
            await self.get_item(schedule_id)  # ownership check
        reminder = Reminder(
            user_id=self.user.id,
            schedule_id=schedule_id,
            remind_at=remind_at,
            message=message.strip()[:500],
        )
        self.session.add(reminder)
        await self.session.flush()
        return reminder

    async def delete_reminder(self, reminder_id: int) -> None:
        result = await self.session.execute(
            select(Reminder).where(
                Reminder.id == reminder_id,
                Reminder.user_id == self.user.id,
            )
        )
        reminder = result.scalar_one_or_none()
        if reminder is None:
            raise NotFoundError("Напоминание не найдено.")
        await self.session.delete(reminder)
        await self.session.flush()

    # ---------------- уведомления ----------------
    async def list_notifications(
        self, *, unread_only: bool = False, limit: int = 50
    ) -> list[Notification]:
        stmt = select(Notification).where(
            Notification.user_id == self.user.id
        )
        if unread_only:
            stmt = stmt.where(Notification.is_read.is_(False))
        stmt = stmt.order_by(Notification.created_at.desc()).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def unread_count(self) -> int:
        result = await self.session.execute(
            select(Notification)
            .where(
                Notification.user_id == self.user.id,
                Notification.is_read.is_(False),
            )
            .with_only_columns(Notification.id)
        )
        return len(result.all())

    async def mark_read(self, notification_id: int) -> None:
        await self.session.execute(
            update(Notification)
            .where(
                Notification.id == notification_id,
                Notification.user_id == self.user.id,
            )
            .values(is_read=True, read_at=datetime.now(timezone.utc))
        )
        await self.session.flush()

    async def mark_all_read(self) -> int:
        result = await self.session.execute(
            update(Notification)
            .where(
                Notification.user_id == self.user.id,
                Notification.is_read.is_(False),
            )
            .values(is_read=True, read_at=datetime.now(timezone.utc))
        )
        await self.session.flush()
        return result.rowcount or 0
