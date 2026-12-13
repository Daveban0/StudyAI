"""Настройка структурированного логирования с маскированием секретов.

Правила:
- пароли, токены, API-ключи и заголовки авторизации не пишутся в логи;
- значения, похожие на ключи (sk-..., Bearer ...), маскируются автоматически.
"""
from __future__ import annotations

import logging
import re
import sys
from typing import Any

# Паттерны, которые всегда маскируются в сообщениях логов
_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Bearer-токены и JWT
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE), r"\1***"),
    (re.compile(r"\beyJ[A-Za-z0-9._\-]{10,}"), "***"),
    # OpenAI-подобные ключи: sk-..., sk-or-..., gsk_...
    (re.compile(r"\b(sk|gsk|pk|rk)[-_][A-Za-z0-9._\-]{8,}"), "***"),
    # google api key (AIza...)
    (re.compile(r"\bAIza[A-Za-z0-9_\-]{10,}"), "***"),
    # ключи вида "api_key": "value" / api-key=value
    (
        re.compile(
            r"""((?:api[_-]?key|apikey|password|passwd|secret|token)""" 
            r"""["']?\s*[:=]\s*["']?)[^\s"',;}&]+""",
            re.IGNORECASE,
        ),
        r"\1***",
    ),
]

# Дополнительные точные значения (секреты из окружения) для полного удаления
_EXACT_SECRETS: set[str] = set()


def register_secret(value: str | None) -> None:
    """Добавить точное значение секрета для маскировки в логах."""
    if value and len(value) >= 6:
        _EXACT_SECRETS.add(value)


def redact(text: str) -> str:
    """Маскирует секреты в тексте."""
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    for secret in _EXACT_SECRETS:
        if secret in text:
            text = text.replace(secret, "***")
    return text


class RedactionFilter(logging.Filter):
    """Фильтр логов: маскирует секреты в сообщениях и аргументах."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 — не ломаем логирование из-за битого формата
            return True
        record.msg = redact(message)
        record.args = ()
        return True


def setup_logging(level: str = "INFO") -> None:
    """Инициализирует единый формат логирования backend-а."""
    root = logging.getLogger()
    root.setLevel(level.upper())

    # Убираем дублирующие хендлеры (важно для перезапуска/тестов)
    for handler in list(root.handlers):
        root.removeHandler(handler)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    handler.addFilter(RedactionFilter())
    root.addHandler(handler)

    # Гасим избыточные логи сторонних библиотек
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)

    # Регистрируем текущие секреты окружения для маскировки
    from app.core.config import settings  # локальный импорт во избежание циклов

    register_secret(settings.ai_api_key_value)
    register_secret(settings.vision_api_key_value)
    register_secret(settings.JWT_SECRET.get_secret_value())
    register_secret(settings.SMTP_PASSWORD.get_secret_value())
    register_secret(settings.ENCRYPTION_KEY)


def safe_log_extra(**kwargs: Any) -> dict[str, Any]:
    """Подготовка extras для логов: значения проходят через redact()."""
    return {k: redact(str(v)) for k, v in kwargs.items()}
