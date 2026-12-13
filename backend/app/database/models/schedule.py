"""Модели расписания и уведомлений: schedules, reminders, notifications."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.database.models._types import ts_column, ts_onupdate_column

SCHEDULE_KINDS: tuple[str, ...] = ("lesson", "task", "deadline", "other")
NOTIFICATION_KINDS: tuple[str, ...] = (
    "info",
    "success",
    "warning",
    "reminder",
    "system",
    "announcement",
)


class Schedule(Base):
    """Урок/учебная задача/дедлайн. Время хранится в UTC."""

    __tablename__ = "schedules"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('lesson','task','deadline','other')", name="kind_valid"
        ),
        Index("ix_schedules_user_id_start_at", "user_id", "start_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    subject: Mapped[str | None] = mapped_column(String(100), nullable=True)
    kind: Mapped[str] = mapped_column(
        String(16), nullable=False, default="task", server_default="task"
    )
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_completed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = ts_column()
    updated_at: Mapped[datetime] = ts_onupdate_column()

    reminders: Mapped[list["Reminder"]] = relationship(
        back_populates="schedule",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )


class Reminder(Base):
    """Напоминание (время в UTC). После перезапуска восстанавливается из БД."""

    __tablename__ = "reminders"
    __table_args__ = (
        Index("ix_reminders_is_sent_remind_at", "is_sent", "remind_at"),
        Index("ix_reminders_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    schedule_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("schedules.id", ondelete="SET NULL"),
        nullable=True,
    )
    remind_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_sent: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = ts_column()

    schedule: Mapped[Schedule | None] = relationship(back_populates="reminders")


class Notification(Base):
    """Внутренний центр уведомлений (колокольчик)."""

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('info','success','warning','reminder','system','announcement')",
            name="kind_valid",
        ),
        Index("ix_notifications_user_id_is_read_created_at", "user_id", "is_read", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    kind: Mapped[str] = mapped_column(
        String(16), nullable=False, default="info", server_default="info"
    )
    link: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_read: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = ts_column()
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
