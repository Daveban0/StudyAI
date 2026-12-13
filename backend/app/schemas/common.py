"""Общие схемы API: ответы ошибок и healthcheck."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    """Единый формат ошибки API."""

    detail: str = Field(description="Понятное сообщение на русском языке")
    code: str | None = Field(default=None, description="Машиночитаемый код ошибки")
    extra: Any | None = Field(default=None, description="Дополнительные данные (необязательно)")


class AIStatus(BaseModel):
    """Статус настройки ИИ — без каких-либо секретов."""

    provider: str
    chat_model_configured: bool
    vision_provider: str
    vision_model_configured: bool
    api_key_configured: bool


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    app: str
    version: str
    environment: str
    database: Literal["ok", "error"]
    redis: Literal["ok", "error"]
    ai: AIStatus


class MessageResponse(BaseModel):
    """Простой ответ «успех/сообщение»."""

    message: str
