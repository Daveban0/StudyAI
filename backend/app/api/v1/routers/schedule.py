"""Эндпоинты расписания: события, напоминания, уведомления."""
from __future__ import annotations

import logging
from datetime import datetime

from fastapi import APIRouter, Query, status

from app.api.dependencies import CurrentUser, DbDep
from app.schemas.schedule import (
    NotificationOut,
    ReminderIn,
    ReminderOut,
    ScheduleIn,
    ScheduleOut,
    ScheduleUpdateIn,
    StatusIn,
)
from app.services.schedule import ScheduleService
from app.services.schedule.service import to_out

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/schedule", tags=["schedule"])
notifications_router = APIRouter(prefix="/notifications", tags=["notifications"])


# ---------------- события ----------------
@router.get("", response_model=list[ScheduleOut], summary="События расписания")
async def list_schedule(
    user: CurrentUser,
    db: DbDep,
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
) -> list[ScheduleOut]:
    service = ScheduleService(db, user)
    items = await service.list_items(start, end)
    return [to_out(i) for i in items]


@router.post(
    "",
    response_model=ScheduleOut,
    status_code=status.HTTP_201_CREATED,
    summary="Создать событие (с напоминанием)",
)
async def create_schedule(
    payload: ScheduleIn, user: CurrentUser, db: DbDep
) -> ScheduleOut:
    service = ScheduleService(db, user)
    item = await service.create_item(
        title=payload.title,
        kind=payload.kind,
        subject=payload.subject,
        start_at=payload.start_at,
        end_at=payload.end_at,
        notes=payload.notes,
        reminder_at=payload.reminder_at,
        reminder_message=payload.reminder_message,
    )
    return to_out(item)


@router.patch(
    "/{item_id}",
    response_model=ScheduleOut,
    summary="Изменить событие",
)
async def update_schedule(
    item_id: int, payload: ScheduleUpdateIn, user: CurrentUser, db: DbDep
) -> ScheduleOut:
    service = ScheduleService(db, user)
    item = await service.update_item(
        item_id,
        title=payload.title,
        kind=payload.kind,
        subject=payload.subject,
        start_at=payload.start_at,
        end_at=payload.end_at,
        notes=payload.notes,
    )
    return to_out(item)


@router.patch(
    "/{item_id}/status",
    response_model=ScheduleOut,
    summary="Отметить выполненным / снять отметку",
)
async def set_status(
    item_id: int, payload: StatusIn, user: CurrentUser, db: DbDep
) -> ScheduleOut:
    service = ScheduleService(db, user)
    item = await service.set_completed(item_id, payload.is_completed)
    return to_out(item)


@router.delete("/{item_id}", summary="Удалить событие")
async def delete_schedule(
    item_id: int, user: CurrentUser, db: DbDep
) -> dict[str, str]:
    service = ScheduleService(db, user)
    await service.delete_item(item_id)
    return {"message": "Событие удалено."}


# ---------------- напоминания ----------------
@router.get(
    "/reminders", response_model=list[ReminderOut], summary="Напоминания"
)
async def list_reminders(user: CurrentUser, db: DbDep) -> list[ReminderOut]:
    service = ScheduleService(db, user)
    reminders = await service.list_reminders()
    return [ReminderOut.model_validate(r) for r in reminders]


@router.post(
    "/reminders",
    response_model=ReminderOut,
    status_code=status.HTTP_201_CREATED,
    summary="Добавить напоминание",
)
async def add_reminder(
    payload: ReminderIn, user: CurrentUser, db: DbDep
) -> ReminderOut:
    service = ScheduleService(db, user)
    reminder = await service.add_reminder(
        remind_at=payload.remind_at,
        message=payload.message,
        schedule_id=payload.schedule_id,
    )
    return ReminderOut.model_validate(reminder)


@router.delete("/reminders/{reminder_id}", summary="Удалить напоминание")
async def delete_reminder(
    reminder_id: int, user: CurrentUser, db: DbDep
) -> dict[str, str]:
    service = ScheduleService(db, user)
    await service.delete_reminder(reminder_id)
    return {"message": "Напоминание удалено."}


# ---------------- уведомления ----------------
@notifications_router.get(
    "", response_model=list[NotificationOut], summary="Уведомления"
)
async def list_notifications(
    user: CurrentUser,
    db: DbDep,
    unread_only: bool = Query(default=False),
) -> list[NotificationOut]:
    service = ScheduleService(db, user)
    items = await service.list_notifications(unread_only=unread_only)
    return [NotificationOut.model_validate(n) for n in items]


@notifications_router.get(
    "/unread-count", summary="Счётчик непрочитанных"
)
async def unread_count(user: CurrentUser, db: DbDep) -> dict[str, int]:
    service = ScheduleService(db, user)
    return {"count": await service.unread_count()}


@notifications_router.post(
    "/{notification_id}/read", summary="Прочитать уведомление"
)
async def mark_read(
    notification_id: int, user: CurrentUser, db: DbDep
) -> dict[str, str]:
    service = ScheduleService(db, user)
    await service.mark_read(notification_id)
    return {"message": "Прочитано."}


@notifications_router.post(
    "/read-all", summary="Прочитать все уведомления"
)
async def mark_all_read(user: CurrentUser, db: DbDep) -> dict[str, int]:
    service = ScheduleService(db, user)
    count = await service.mark_all_read()
    return {"updated": count}
