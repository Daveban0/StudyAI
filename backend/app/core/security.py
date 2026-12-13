"""Безопасность: хеширование паролей (Argon2), JWT, CSRF, установка кук.

Никогда не логирует и не возвращает секреты наружу.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import (
    InvalidHashError,
    VerificationError,
    VerifyMismatchError,
)

from app.core.config import settings

# ---------- Cookie-имена ----------
ACCESS_COOKIE = "sa_access"
REFRESH_COOKIE = "sa_refresh"
CSRF_COOKIE = "sa_csrf"
CSRF_HEADER = "X-CSRF-Token"

# ---------- Argon2 (стойкое хеширование паролей) ----------
_hasher = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=2)

JWT_ALGORITHM = "HS256"
TokenKind = Literal["access", "refresh"]


def hash_password(password: str) -> str:
    """Хеширует пароль (Argon2id)."""
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Проверяет пароль против хеша. Неверный хеш → False (не исключение)."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except (InvalidHashError, VerificationError):
        return False


# ---------- Парольная политика (единая для backend/frontend) ----------
PASSWORD_POLICY_MESSAGE = (
    "Пароль должен содержать минимум 8 символов, "
    "хотя бы одну строчную и одну заглавную букву и цифру."
)


def validate_password_policy(password: str) -> str | None:
    """Возвращает текст ошибки или None, если пароль достаточно сложный."""
    if len(password) < 8:
        return PASSWORD_POLICY_MESSAGE
    if not any(c.islower() for c in password):
        return PASSWORD_POLICY_MESSAGE
    if not any(c.isupper() for c in password):
        return PASSWORD_POLICY_MESSAGE
    if not any(c.isdigit() for c in password):
        return PASSWORD_POLICY_MESSAGE
    return None


# ---------- JWT ----------
def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_token(
    user_id: int,
    role: str,
    kind: TokenKind,
    *,
    expires_delta: timedelta | None = None,
) -> str:
    if expires_delta is None:
        if kind == "access":
            expires_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        else:
            expires_delta = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    now = _now()
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "kind": kind,
        "iat": now,
        "exp": now + expires_delta,
        "jti": secrets.token_hex(8),
    }
    secret = (
        settings.JWT_SECRET.get_secret_value()
        if kind == "access"
        else settings.jwt_refresh_secret_value
    )
    return jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)


def decode_token(token: str, expected_kind: TokenKind) -> dict[str, Any] | None:
    """Верифицирует JWT. Любая ошибка → None (без деталей наружу)."""
    secret = (
        settings.JWT_SECRET.get_secret_value()
        if expected_kind == "access"
        else settings.jwt_refresh_secret_value
    )
    try:
        payload = jwt.decode(token, secret, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None
    if payload.get("kind") != expected_kind:
        return None
    if not payload.get("sub"):
        return None
    return payload


def generate_refresh_value() -> str:
    """Сырое значение refresh-токена (высокая энтропия)."""
    return secrets.token_urlsafe(48)


def hash_token_value(raw_value: str) -> str:
    """SHA-256 сырых значений токенов (в БД хранится только хеш)."""
    return hashlib.sha256(raw_value.encode("utf-8")).hexdigest()


# ---------- CSRF (double-submit cookie) ----------
def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def csrf_tokens_match(cookie_value: str | None, header_value: str | None) -> bool:
    if not cookie_value or not header_value:
        return False
    return hmac.compare_digest(cookie_value, header_value)


# ---------- Установка кук ----------
def _cookie_common_kwargs() -> dict[str, Any]:
    return {
        "samesite": settings.COOKIE_SAMESITE,
        "secure": settings.COOKIE_SECURE,
    }


def set_auth_cookies(response: Any, access_token: str, refresh_token: str) -> None:
    """HttpOnly-куки с JWT. refresh — узкий path (только auth-эндпоинты)."""
    common = _cookie_common_kwargs()
    max_access = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    max_refresh = settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600
    response.set_cookie(
        ACCESS_COOKIE,
        access_token,
        max_age=max_access,
        httponly=True,
        path="/api",
        **common,
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh_token,
        max_age=max_refresh,
        httponly=True,
        # Путь /api, а не /api/v1/auth: браузер в iframe может не сохранить
        # короткоживущую access-куку, и тогда единственный работающий
        # credential — refresh-кука. Она HttpOnly и уходит только на свой API.
        path="/api",
        **common,
    )


def set_csrf_cookie(response: Any, token: str) -> None:
    """CSRF-кука читается JS (не HttpOnly) — для double-submit."""
    response.set_cookie(
        CSRF_COOKIE,
        token,
        max_age=24 * 3600,
        httponly=False,
        path="/",
        **_cookie_common_kwargs(),
    )


def clear_auth_cookies(response: Any) -> None:
    common = _cookie_common_kwargs()
    response.delete_cookie(ACCESS_COOKIE, path="/api", **common)
    response.delete_cookie(REFRESH_COOKIE, path="/api", **common)
    # старый путь тоже чистим — на случай, если кука осталась от прежней версии
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth", **common)


def get_client_ip(request: Any) -> str:
    """IP клиента с учётом прокси (Nginx X-Real-IP)."""
    forwarded = request.headers.get("X-Real-IP")
    if forwarded:
        return forwarded.strip()[:64]
    client = getattr(request, "client", None)
    return (client.host if client else "unknown") or "unknown"
