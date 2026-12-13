"""Проверки внешних URL (SSRF-защита).

Администратор может указать собственный AI_BASE_URL — он сохраняется в БД.
Чтобы такой URL нельзя было направить на внутреннюю инфраструктуру
(loopback, приватные сети, cloud metadata), выполняется статическая проверка
схемы, учётных данных и хоста. Дополнительно HTTP-клиент провайдеров не
следует редиректам (см. `BaseAIProvider._get_client`).
"""
from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit

from app.core.exceptions import ValidationAppError

# Хосты, которые никогда не должны использоваться как AI-провайдер.
_BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata",
    "metadata.google.internal",
    "metadata.google",
    "instance-data",
    "kubernetes.default",
    "kubernetes.default.svc",
}
_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa")

_IP_LITERAL = re.compile(r"^[0-9a-fA-F:.]+$")


def ensure_safe_base_url(url: str, *, field: str = "AI_BASE_URL") -> str:
    """Возвращает нормализованный URL или кидает ValidationAppError.

    Разрешены только http/https без логина/пароля и без приватных адресов.
    """
    value = (url or "").strip()
    if not value:
        return ""
    if len(value) > 500:
        raise ValidationAppError(f"{field}: слишком длинный URL (макс. 500 символов).")

    parts = urlsplit(value)
    if parts.scheme not in ("http", "https"):
        raise ValidationAppError(f"{field}: допустимы только http и https.")
    if parts.username or parts.password:
        raise ValidationAppError(f"{field}: логин и пароль в URL запрещены.")

    host = (parts.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise ValidationAppError(f"{field}: не указан хост.")
    if parts.port is not None and not 0 < parts.port < 65536:
        raise ValidationAppError(f"{field}: некорректный порт.")

    if host in _BLOCKED_HOSTNAMES or host.endswith(_BLOCKED_SUFFIXES):
        raise ValidationAppError(
            f"{field}: внутренние и локальные адреса запрещены."
        )

    if _IP_LITERAL.match(host):
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            raise ValidationAppError(f"{field}: некорректный IP-адрес.")
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            raise ValidationAppError(
                f"{field}: приватные и служебные IP-адреса запрещены."
            )

    return value.rstrip("/")
