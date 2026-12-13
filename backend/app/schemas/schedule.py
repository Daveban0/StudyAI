"""Pydantic-схемы расписания, напоминаний и уведомлений."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ScheduleIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    kind: Literal["lesson", "task", "deadline", "other"] = "task"
    subject: str | None = Field(default=None, max_length=100)
    start_at: datetime
    end_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=5000)
    # Одновременное создание напоминания (за N минут указывается remind_at)
    reminder_at: datetime | None = None
    reminder_message: str | None = Field(default=None, max_length=500)

    @field_validator("subject")
    @classmethod
    def _subject(cls, v: str | None) -> str | None:
        return v.strip().lower() if v else None


class ScheduleUpdateIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    kind: Literal["lesson", "task", "deadline", "other"] | None = None
    subject: str | None = Field(default=None, max_length=100)
    start_at: datetime | None = None
    end_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("subject")
    @classmethod
    def _subject(cls, v: str | None) -> str | None:
        return v.strip().lower() if v else None


class ScheduleOut(BaseModel):
    id: int
    title: str
    kind: str
    subject: str | None
    start_at: datetime
    end_at: datetime | None
    notes: str | None
    is_completed: bool
    # planned | done | missed (выводится из времени и is_completed)
    status: str
    reminders: list["ReminderOut"] = []
    created_at: datetime

    model_config = {"from_attributes": True}


class ReminderIn(BaseModel):
    remind_at: datetime
    message: str = Field(min_length=1, max_length=500)
    schedule_id: int | None = None


class ReminderOut(BaseModel):
    id: int
    schedule_id: int | None
    remind_at: datetime
    message: str
    is_sent: bool

    model_config = {"from_attributes": True}


class StatusIn(BaseModel):
    is_completed: bool


class NotificationOut(BaseModel):
    id: int
    title: str
    body: str
    kind: str
    link: str | None
    is_read: bool
    created_at: datetime

    model_config = {"from_attributes": True}
