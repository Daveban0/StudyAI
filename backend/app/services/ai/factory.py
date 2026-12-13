"""Фабрика AI-провайдеров + слияние настроек (.env ↔ БД).

Правило приоритета: настройки из БД (ai_provider_settings, use_env=False)
имеют приоритет над .env; кнопка «сброс к .env» возвращает use_env=True.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings as app_settings
from app.core.encryption import decrypt_value
from app.core.exceptions import AINotConfiguredError
from app.database.models import AIProviderSetting
from app.database.repositories import AIProviderSettingRepository
from app.services.ai.base import BaseAIProvider
from app.services.ai.providers import (
    AnthropicProvider,
    GeminiProvider,
    OpenAICompatibleProvider,
)

logger = logging.getLogger(__name__)

Scope = Literal["chat", "vision"]

PROVIDER_REGISTRY: dict[str, type[BaseAIProvider]] = {
    "openai_compatible": OpenAICompatibleProvider,
    "gemini": GeminiProvider,
    "anthropic": AnthropicProvider,
}


@dataclass
class AIConfig:
    """Итоговая конфигурация одного scope (chat/vision)."""

    provider: str
    api_key: str
    base_url: str
    model: str | None
    temperature: float
    max_tokens: int
    timeout: float
    extra_headers: dict[str, str] = field(default_factory=dict)

    @property
    def configured(self) -> bool:
        return bool(self.model and self.api_key)


def load_env_config(scope: Scope) -> AIConfig:
    """Настройки из переменных окружения (.env)."""
    if scope == "chat":
        provider = app_settings.AI_PROVIDER
        api_key = app_settings.ai_api_key_value
        base_url = app_settings.AI_BASE_URL
        model = app_settings.AI_CHAT_MODEL or None
    else:
        provider = app_settings.vision_provider
        api_key = app_settings.vision_api_key_value
        base_url = app_settings.vision_base_url
        model = app_settings.vision_model
    return AIConfig(
        provider=provider,
        api_key=api_key,
        base_url=base_url,
        model=model,
        temperature=app_settings.AI_TEMPERATURE,
        max_tokens=app_settings.AI_MAX_TOKENS,
        timeout=app_settings.AI_TIMEOUT,
        extra_headers=app_settings.ai_extra_headers,
    )


def merge_db_config(base: AIConfig, row: AIProviderSetting | None) -> AIConfig:
    """Наложение настроек из БД поверх .env (при use_env=False)."""
    if row is None or row.use_env:
        return base
    api_key = base.api_key
    if row.api_key_encrypted:
        decrypted = decrypt_value(row.api_key_encrypted)
        if decrypted:
            api_key = decrypted
        else:
            logger.error(
                "Не удалось расшифровать ключ ИИ из БД — используем .env"
            )
    return AIConfig(
        provider=row.provider or base.provider,
        api_key=api_key,
        base_url=row.base_url if row.base_url is not None else base.base_url,
        model=row.model if row.model is not None else base.model,
        temperature=(
            row.temperature if row.temperature is not None else base.temperature
        ),
        max_tokens=row.max_tokens if row.max_tokens is not None else base.max_tokens,
        timeout=row.timeout if row.timeout is not None else base.timeout,
        extra_headers=(
            row.extra_headers if row.extra_headers else base.extra_headers
        ),
    )


async def get_ai_config(session: AsyncSession, scope: Scope = "chat") -> AIConfig:
    """Конфигурация ИИ: .env + приоритет БД (админ-панель, этап 11)."""
    row = await AIProviderSettingRepository(session).get_by_scope(scope)
    return merge_db_config(load_env_config(scope), row)


def create_provider(
    config: AIConfig, *, client=None  # type: ignore[no-untyped-def]
) -> BaseAIProvider:
    """Создаёт адаптер провайдера по конфигурации (Strategy + Factory)."""
    cls = PROVIDER_REGISTRY.get(config.provider)
    if cls is None:
        raise AINotConfiguredError(
            f"Неизвестный тип провайдера ИИ: {config.provider}"
        )
    return cls(
        api_key=config.api_key,
        base_url=config.base_url,
        timeout=config.timeout,
        extra_headers=config.extra_headers,
        client=client,
    )


def require_chat_configured(config: AIConfig) -> None:
    if not config.configured:
        raise AINotConfiguredError()
