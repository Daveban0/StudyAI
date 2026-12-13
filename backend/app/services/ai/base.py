"""Базовый интерфейс AI-провайдеров (паттерн Adapter / Strategy).

Любой новый провайдер реализует BaseAIProvider и регистрируется в factory.
Все запросы идут только через backend; ключи никогда не покидают сервер.
"""
from __future__ import annotations

import abc
import logging
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Literal

import httpx

from app.core.exceptions import AIProviderError, ExternalServiceError

logger = logging.getLogger(__name__)

Role = Literal["system", "user", "assistant"]


@dataclass
class AIMessage:
    role: Role
    content: str


@dataclass
class ImageAttachment:
    """Изображение (base64) для мультимодальных моделей."""

    data_b64: str
    mime_type: str


@dataclass
class AIChatResult:
    content: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    finish_reason: str | None = None


@dataclass
class AIStreamEnd:
    """Итоговые метаданные потока (токены и т.п.)."""

    model: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    finish_reason: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class BaseAIProvider(abc.ABC):
    """Универсальный интерфейс text/vision-провайдера."""

    provider_type: str = "base"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "",
        timeout: float = 60.0,
        extra_headers: dict[str, str] | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = (base_url or "").rstrip("/")
        self.timeout = timeout
        self.extra_headers = extra_headers or {}
        # client позволяет подставить MockTransport в тестах
        self._client = client

    # ---------------- публичный API ----------------
    @abc.abstractmethod
    async def chat(
        self,
        messages: list[AIMessage],
        *,
        model: str,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        images: list[ImageAttachment] | None = None,
    ) -> AIChatResult:
        """Однократный запрос без потоковой выдачи."""

    @abc.abstractmethod
    def stream(
        self,
        messages: list[AIMessage],
        *,
        model: str,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        images: list[ImageAttachment] | None = None,
    ) -> AsyncIterator[str]:
        """Потоковая выдача текстовых фрагментов (SSE у провайдера)."""

    async def list_models(self) -> list[str]:
        """Список моделей, если провайдер поддерживает эндпоинт."""
        raise NotImplementedError

    # ---------------- вспомогательное ----------------
    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.timeout),
                follow_redirects=False,  # SSRF-защита: не ходим по редиректам
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()

    def _require_configured(self) -> None:
        if not self.api_key:
            raise AIProviderError(
                "ИИ не настроен: администратор не указал API-ключ."
            )

    def map_http_error(self, status_code: int) -> None:
        """Единый маппинг ошибок внешнего API → понятные русские сообщения."""
        if status_code in (401, 403):
            raise AIProviderError(
                "Сервис ИИ отклонил авторизацию: проверьте API-ключ "
                "администратором."
            )
        if status_code == 404:
            raise AIProviderError(
                "Модель не найдена: проверьте название модели в настройках."
            )
        if status_code == 429:
            raise AIProviderError(
                "Провайдер ИИ временно ограничил запросы (лимит 429). "
                "Попробуйте позже."
            )
        if status_code == 400:
            raise AIProviderError(
                "Провайдер отклонил запрос: проверьте настройки модели."
            )
        if status_code >= 500:
            raise ExternalServiceError()
        raise AIProviderError()

    @staticmethod
    def map_transport_error(exc: Exception) -> None:
        """Таймауты/сетевые ошибки → безопасные сообщения."""
        if isinstance(exc, httpx.TimeoutException):
            raise AIProviderError(
                "ИИ не ответил вовремя. Попробуйте ещё раз."
            ) from None
        if isinstance(exc, httpx.HTTPError):
            logger.warning("Сетевая ошибка AI-провайдера: %s", type(exc).__name__)
            raise AIProviderError(
                "Не удалось связаться с сервисом ИИ. Проверьте настройки."
            ) from None
