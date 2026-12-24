"""Pydantic-схемы админ-панели (этап 11).

Ключи ИИ никогда не отдаются в открытом виде: только `api_key_masked`
и флаг `api_key_configured`.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.config import AIProviderType
from app.utils.url_guard import ensure_safe_base_url

AdminScope = Literal["chat", "vision"]


class AISettingsIn(BaseModel):
    """Сохранение настроек провайдера в БД (приоритет над .env)."""

    provider: AIProviderType = "openai_compatible"
    base_url: str = Field(default="", max_length=500)
    model: str = Field(default="", max_length=120)
    # Пустая строка / None → оставить сохранённый ключ без изменений.
    api_key: str | None = Field(default=None, max_length=500)
    timeout: float = Field(default=60.0, ge=1, le=300)
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int = Field(default=2048, ge=1, le=200_000)
    extra_headers: dict[str, str] = Field(default_factory=dict)

    @field_validator("base_url")
    @classmethod
    def _check_base_url(cls, v: str) -> str:
        return ensure_safe_base_url(v)

    @field_validator("extra_headers")
    @classmethod
    def _check_headers(cls, v: dict[str, str]) -> dict[str, str]:
        if len(v) > 20:
            raise ValueError("Слишком много дополнительных заголовков (макс. 20).")
        for key, value in v.items():
            if not key or len(key) > 100 or any(c in key for c in " \r\n:"):
                raise ValueError("Некорректное имя HTTP-заголовка.")
            if len(str(value)) > 1000 or any(c in str(value) for c in "\r\n"):
                raise ValueError("Некорректное значение HTTP-заголовка.")
        return {k: str(v) for k, v in v.items()}


class AISettingsOut(BaseModel):
    scope: AdminScope
    use_env: bool
    provider: str
    base_url: str
    model: str
    api_key_configured: bool
    api_key_masked: str | None
    timeout: float
    temperature: float
    max_tokens: int
    extra_headers: dict[str, str]
    updated_at: datetime | None
    source: Literal["db", "env"]
    env: dict[str, str | bool | float | int]


class AITestIn(BaseModel):
    """Проверка соединения: либо сохранённые настройки, либо черновик формы."""

    provider: AIProviderType | None = None
    base_url: str | None = Field(default=None, max_length=500)
    model: str | None = Field(default=None, max_length=120)
    api_key: str | None = Field(default=None, max_length=500)
    timeout: float | None = Field(default=None, ge=1, le=300)
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=1, le=200_000)
    extra_headers: dict[str, str] | None = None

    @field_validator("base_url")
    @classmethod
    def _check_base_url(cls, v: str | None) -> str | None:
        return ensure_safe_base_url(v or "") or None


class AIKeyIn(BaseModel):
    """Подключение по одному ключу: провайдер и модель определяются сами.

    Для Arena API и любых своих шлюзов можно явно указать адрес API
    и модель — они имеют приоритет над пресетом.
    """

    api_key: str = Field(min_length=8, max_length=500)
    base_url: str = Field(default="", max_length=500)
    model: str = Field(default="", max_length=120)

    @field_validator("base_url")
    @classmethod
    def _check_base_url(cls, v: str) -> str:
        return ensure_safe_base_url(v or "")

    @field_validator("api_key")
    @classmethod
    def _strip(cls, v: str) -> str:
        value = v.strip()
        if not value or any(c.isspace() for c in value):
            raise ValueError("Ключ не должен содержать пробелов.")
        return value


class AIConnectOut(BaseModel):
    """Результат «вставил ключ → подключилось»."""

    ok: bool
    provider: str
    provider_label: str
    model: str
    base_url: str
    latency_ms: int
    error: str | None = None
    settings: AISettingsOut


class AITestOut(BaseModel):
    ok: bool
    provider: str
    model: str
    latency_ms: int
    reply_preview: str
    error: str | None = None


class LimitsIn(BaseModel):
    ai_daily_limit: int = Field(ge=1, le=100_000)
    ai_hourly_limit: int = Field(ge=1, le=10_000)
    auth_rate_limit: int = Field(ge=1, le=1_000)


class LimitsOut(LimitsIn):
    updated_at: datetime | None = None


class AdminUserOut(BaseModel):
    id: int
    email: str
    name: str
    role: str
    is_blocked: bool
    is_onboarded: bool
    created_at: datetime | None
    last_login_at: datetime | None


class AdminUsersOut(BaseModel):
    items: list[AdminUserOut]
    total: int
    page: int
    page_size: int


class BlockIn(BaseModel):
    is_blocked: bool


class RoleIn(BaseModel):
    role: Literal["user", "admin"]


class AnnouncementIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(default="", max_length=5000)
    link: str | None = Field(default=None, max_length=500)

    @field_validator("link")
    @classmethod
    def _check_link(cls, v: str | None) -> str | None:
        if not v:
            return None
        # Разрешены только внутренние пути приложения — внешние ссылки
        # в уведомлениях не нужны и небезопасны.
        if not v.startswith("/") or v.startswith("//"):
            raise ValueError("Ссылка должна быть внутренним путём, например /tests.")
        return v


class AnnouncementOut(BaseModel):
    id: int
    title: str
    body: str
    link: str | None
    is_active: bool
    created_at: datetime | None
    delivered_to: int = 0


class AdminOverviewOut(BaseModel):
    users_total: int
    users_active_30d: int
    users_blocked: int
    ai_requests_today: int
    tests_today: int
    notes_total: int
    database: str
    redis: str
    scheduler_running: bool
    ai_chat_configured: bool
    ai_vision_configured: bool
    recent_errors: list[dict[str, str]]
