"""Модели пользователей: users, refresh_tokens, user_settings, user_subjects."""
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
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.database.models._types import JSONType, ts_column, ts_onupdate_column

# Доступные предметы (единый каталог для чата, конспектов, тестов)
SUBJECTS: tuple[str, ...] = (
    "математика",
    "русский язык",
    "литература",
    "физика",
    "химия",
    "биология",
    "история",
    "география",
    "информатика",
    "английский язык",
)

EDUCATION_LEVELS: tuple[str, ...] = (
    "начальная школа",
    "средняя школа",
    "старшая школа",
    "колледж/техникум",
    "университет",
    "самообразование",
)

EXPLANATION_FORMATS: tuple[str, ...] = (
    "просто и коротко",
    "подробно с примерами",
    "с формулами и шагами",
    "как для экзамена",
)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)

    # Ограничения/индексы — после определения колонок (email нужен для индекса)
    __table_args__ = (
        CheckConstraint("role IN ('user','admin')", name="role_valid"),
        CheckConstraint("length(email) >= 3", name="email_len_valid"),
        Index("ix_users_email_lower", func.lower(email)),
    )
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="user")
    is_blocked: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    is_onboarded: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = ts_column()
    updated_at: Mapped[datetime] = ts_onupdate_column()
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
    settings: Mapped["UserSettings | None"] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        uselist=False,
        lazy="selectin",
    )
    subjects: Mapped[list["UserSubject"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
        order_by="UserSubject.id",
    )


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (Index("ix_refresh_tokens_user_id", "user_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = ts_column()

    user: Mapped[User] = relationship(back_populates="refresh_tokens", lazy="selectin")


class UserSettings(Base):
    __tablename__ = "user_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, default="Europe/Moscow"
    )
    grade: Mapped[str | None] = mapped_column(String(32), nullable=True)  # класс/курс
    education_level: Mapped[str | None] = mapped_column(String(64), nullable=True)
    study_goals: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation_format: Mapped[str | None] = mapped_column(String(64), nullable=True)
    theme: Mapped[str] = mapped_column(
        String(8), nullable=False, default="light", server_default="light"
    )
    notify_browser: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    notify_email: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    extra: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = ts_column()
    updated_at: Mapped[datetime] = ts_onupdate_column()

    user: Mapped[User] = relationship(back_populates="settings")


class UserSubject(Base):
    __tablename__ = "user_subjects"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_user_subjects_user_id_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = ts_column()

    user: Mapped[User] = relationship(back_populates="subjects")
