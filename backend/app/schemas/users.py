"""Pydantic-схемы профиля, онбординга и предметов пользователя."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.database.models import EDUCATION_LEVELS, EXPLANATION_FORMATS


def _validate_timezone(v: str) -> str:
    v = v.strip()
    try:
        ZoneInfo(v)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        raise ValueError(f"Неизвестный часовой пояс: {v}")
    return v


class ProfileOut(BaseModel):
    """Полный профиль (для настроек и формирования ответов ИИ)."""

    id: int
    email: EmailStr
    name: str
    role: str
    is_onboarded: bool
    created_at: datetime
    timezone: str
    grade: str | None = None
    education_level: str | None = None
    study_goals: str | None = None
    explanation_format: str | None = None
    theme: str = "light"
    notify_browser: bool = True
    notify_email: bool = False
    subjects: list[str] = []

    model_config = {"from_attributes": True}


class OnboardingIn(BaseModel):
    """Первый вход: заполнение профиля."""

    name: str | None = Field(default=None, max_length=50)
    grade: str | None = Field(default=None, max_length=32)
    education_level: str | None = None
    subjects: list[str] = Field(default_factory=list, max_length=20)
    study_goals: str | None = Field(default=None, max_length=2000)
    explanation_format: str | None = None
    timezone: str

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str) -> str:
        return _validate_timezone(v)

    @field_validator("education_level")
    @classmethod
    def _level(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        if v not in EDUCATION_LEVELS:
            raise ValueError("Недопустимый уровень образования.")
        return v

    @field_validator("explanation_format")
    @classmethod
    def _format(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        if v not in EXPLANATION_FORMATS:
            raise ValueError("Недопустимый формат объяснений.")
        return v

    @field_validator("subjects")
    @classmethod
    def _subjects(cls, v: list[str]) -> list[str]:
        cleaned: list[str] = []
        for raw in v:
            name = raw.strip().lower()
            if not name:
                continue
            if len(name) > 100:
                raise ValueError("Название предмета слишком длинное.")
            if name not in cleaned:
                cleaned.append(name)
        if len(cleaned) > 20:
            raise ValueError("Не более 20 предметов.")
        return cleaned


class ProfileUpdateIn(BaseModel):
    """Частичное обновление профиля в настройках."""

    name: str | None = Field(default=None, max_length=50)
    grade: str | None = Field(default=None, max_length=32)
    education_level: str | None = None
    study_goals: str | None = Field(default=None, max_length=2000)
    explanation_format: str | None = None
    timezone: str | None = None
    theme: str | None = None
    notify_browser: bool | None = None
    notify_email: bool | None = None

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str | None) -> str | None:
        return _validate_timezone(v) if v else v

    @field_validator("education_level")
    @classmethod
    def _level(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        if v not in EDUCATION_LEVELS:
            raise ValueError("Недопустимый уровень образования.")
        return v

    @field_validator("explanation_format")
    @classmethod
    def _format(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        if v not in EXPLANATION_FORMATS:
            raise ValueError("Недопустимый формат объяснений.")
        return v

    @field_validator("theme")
    @classmethod
    def _theme(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if v not in ("light", "dark"):
            raise ValueError("Тема должна быть light или dark.")
        return v


class SubjectsIn(BaseModel):
    subjects: list[str] = Field(max_length=20)
    primary: str | None = None

    @field_validator("subjects")
    @classmethod
    def _subjects(cls, v: list[str]) -> list[str]:
        cleaned: list[str] = []
        for raw in v:
            name = raw.strip().lower()
            if name and name not in cleaned:
                cleaned.append(name)
        return cleaned


class DeleteAccountIn(BaseModel):
    """Удаление аккаунта требует подтверждения паролем."""

    password: str = Field(min_length=1, max_length=128)
