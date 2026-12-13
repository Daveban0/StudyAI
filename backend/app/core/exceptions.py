"""Иерархия исключений приложения и их пользовательские сообщения.

Любое исключение уровня приложения несёт человекочитаемое сообщение
на русском языке; технические детали (stack trace, ключи, внутренности)
пользователю не отдаются — они пишутся только в лог.
"""
from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Базовое исключение приложения."""

    status_code: int = 400
    code: str = "app_error"
    default_message: str = "Произошла ошибка. Попробуйте ещё раз."

    def __init__(self, message: str | None = None, *, detail: Any = None) -> None:
        self.message = message or self.default_message
        self.detail = detail
        super().__init__(self.message)


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"
    default_message = "Запрошенный ресурс не найден."


class UnauthorizedError(AppError):
    status_code = 401
    code = "unauthorized"
    default_message = "Требуется вход в аккаунт."


class PermissionDeniedError(AppError):
    status_code = 403
    code = "forbidden"
    default_message = "У вас нет прав для этого действия."


class ConflictError(AppError):
    status_code = 409
    code = "conflict"
    default_message = "Конфликт данных. Возможно, ресурс уже существует."


class RateLimitError(AppError):
    status_code = 429
    code = "rate_limited"
    default_message = "Слишком много запросов. Подождите немного и попробуйте снова."


class PayloadTooLargeError(AppError):
    status_code = 413
    code = "payload_too_large"
    default_message = "Файл слишком большой."


class UnsupportedMediaTypeError(AppError):
    status_code = 415
    code = "unsupported_media_type"
    default_message = "Неподдерживаемый тип файла."


class ValidationAppError(AppError):
    status_code = 422
    code = "validation_error"
    default_message = "Проверьте правильность заполнения полей."


class AIProviderError(AppError):
    """Ошибка внешнего AI-провайдера (сообщение уже безопасно для пользователя)."""

    status_code = 502
    code = "ai_provider_error"
    default_message = "Сервис ИИ временно недоступен. Попробуйте позже."


class AINotConfiguredError(AppError):
    status_code = 503
    code = "ai_not_configured"
    default_message = "ИИ-модель не настроена администратором."


class AIVisionNotConfiguredError(AppError):
    status_code = 503
    code = "ai_vision_not_configured"
    default_message = (
        "Разбор фото не настроен: администратор не указал vision-модель. "
        "Вы можете загрузить PDF, TXT или MD-файл — они обрабатываются текстовой моделью."
    )


class AIQuotaExceededError(AppError):
    status_code = 429
    code = "ai_quota_exceeded"
    default_message = "Дневной лимит запросов к ИИ исчерпан. Попробуйте завтра."


class ExternalServiceError(AppError):
    """5xx внешнего сервиса (без деталей для пользователя)."""

    status_code = 502
    code = "external_service_error"
    default_message = "Внешний сервис временно недоступен. Попробуйте позже."
