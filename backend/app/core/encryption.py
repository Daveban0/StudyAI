"""Шифрование API-ключей ИИ (Fernet/AES-GCM) для хранения в БД.

Ключ шифрования — переменная окружения ENCRYPTION_KEY (Fernet key).
В логи и ответы API попадает только шифротекст или маска.
"""
from __future__ import annotations

import logging

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings
from app.core.exceptions import AppError

logger = logging.getLogger(__name__)


class EncryptionNotConfiguredError(AppError):
    status_code = 503
    code = "encryption_not_configured"
    default_message = (
        "Шифрование не настроено: администратор должен задать ENCRYPTION_KEY."
    )


def _fernet() -> Fernet:
    key = (settings.ENCRYPTION_KEY or "").strip()
    if not key:
        raise EncryptionNotConfiguredError()
    try:
        return Fernet(key.encode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        logger.error("Некорректный ENCRYPTION_KEY: %s", type(exc).__name__)
        raise EncryptionNotConfiguredError(
            "Некорректный ENCRYPTION_KEY: требуется ключ формата Fernet."
        ) from None


def encrypt_value(plain: str) -> str:
    """Шифрует строку (API-ключ) для хранения в БД."""
    if not plain:
        return ""
    return _fernet().encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_value(token: str) -> str | None:
    """Расшифровывает значение; при ошибке — None (секрет не раскрываем)."""
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, Exception):  # noqa: BLE001
        logger.error(
            "Не удалось расшифровать API-ключ из БД (битый ключ или ENCRYPTION_KEY)"
        )
        return None


def mask_secret(value: str | None) -> str:
    """Маскировка секрета для отображения: sk-...abc → sk-***abc."""
    if not value:
        return ""
    if len(value) <= 8:
        return "***"
    return f"{value[:4]}***{value[-4:]}"
