"""Модели целей и статистики: learning_goals, usage_statistics, study_sessions."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.database.models._types import JSONType, ts_column, ts_onupdate_column, utcnow

GOAL_STATUSES: tuple[str, ...] = ("active", "done", "cancelled")


class LearningGoal(Base):
    __tablename__ = "learning_goals"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active','done','cancelled')", name="status_valid"
        ),
        Index("ix_learning_goals_user_id_status", "user_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_value: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    current_value: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    unit: Mapped[str] = mapped_column(
        String(32), nullable=False, default="заданий", server_default="заданий"
    )
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )
    created_at: Mapped[datetime] = ts_column()
    updated_at: Mapped[datetime] = ts_onupdate_column()


class UsageStatistic(Base):
    """Агрегаты использования за день (одна строка на пользователя на дату)."""

    __tablename__ = "usage_statistics"
    __table_args__ = (
        UniqueConstraint("user_id", "date", name="uq_usage_statistics_user_id_date"),
        Index("ix_usage_statistics_date", "date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    date: Mapped[date] = mapped_column(Date, nullable=False)
    study_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ai_requests: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ai_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tests_passed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tasks_solved: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    feature_counters: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    updated_at: Mapped[datetime] = ts_onupdate_column()


class StudySession(Base):
    """Честный учёт времени обучения: сессия живёт, пока приходит ping."""

    __tablename__ = "study_sessions"
    __table_args__ = (Index("ix_study_sessions_user_id_started_at", "user_id", "started_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    last_ping_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = ts_column()
