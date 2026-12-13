"""Общие FastAPI-зависимости: текущий пользователь, роли, проверки владельца."""
from __future__ import annotations

import logging

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, PermissionDeniedError, UnauthorizedError
from app.core.security import (
    ACCESS_COOKIE,
    REFRESH_COOKIE,
    decode_token,
    hash_token_value,
)
from app.database.models import User
from app.database.session import get_db
from app.database.repositories import RefreshTokenRepository, UserRepository

logger = logging.getLogger("app")

DbDep = Annotated[AsyncSession, Depends(get_db)]

BEARER_PREFIX = "bearer "


def get_bearer_token(request: Request) -> str | None:
    """Access-токен из заголовка `Authorization: Bearer …` (fallback для
    окружений, где браузер не сохраняет cookie, например iframe-превью)."""
    header = request.headers.get("Authorization")
    if not header or not header.lower().startswith(BEARER_PREFIX):
        return None
    token = header[len(BEARER_PREFIX):].strip()
    return token or None


def get_request_token(request: Request) -> str | None:
    """Токен доступа: cookie (основной режим) или заголовок Authorization."""
    return request.cookies.get(ACCESS_COOKIE) or get_bearer_token(request)


async def _user_from_refresh_cookie(request: Request, db: AsyncSession) -> User | None:
    """Пользователь по refresh-куке (DB-backed сессия), если access-токена нет.

    Зачем: внутри iframe браузер иногда не сохраняет короткоживущую
    access-куку и не отдаёт клиенту токен из тела ответа, но долгоживущую
    refresh-куку присылает всегда (она HttpOnly и живёт на path=/api).
    Refresh-токен хранится в БД хешем, отзывается при выходе и ротации,
    поэтому служит полноценным подтверждением сессии. CSRF для небезопасных
    методов по-прежнему проверяется отдельно.
    """
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        return None
    stored = await RefreshTokenRepository(db).get_valid(hash_token_value(raw))
    if stored is None:
        return None
    user = await UserRepository(db).get_by_id(stored.user_id)
    if user is None or user.is_blocked:
        return None
    return user


async def get_current_user(request: Request, db: DbDep) -> User:
    """Пользователь из HttpOnly-cookie с access JWT или Bearer-заголовка.

    Проверяет подпись, срок, тип токена и блокировку аккаунта.
    """
    raw = get_request_token(request)
    payload = decode_token(raw, "access") if raw else None

    if payload is not None:
        try:
            user_id = int(payload["sub"])
        except (KeyError, ValueError):
            raise UnauthorizedError("Сессия недействительна. Войдите снова.")
        user = await UserRepository(db).get_by_id(user_id)
        if user is None:
            raise UnauthorizedError("Сессия недействительна. Войдите снова.")
        if user.is_blocked:
            raise PermissionDeniedError("Аккаунт заблокирован администратором.")
        return user

    # Запасной путь: сессия подтверждается refresh-кукой (см. _user_from_refresh_cookie)
    user = await _user_from_refresh_cookie(request, db)
    if user is not None:
        return user

    if not raw and not request.cookies.get(REFRESH_COOKIE):
        # Диагностика для разбора проблем с cookie в iframe/превью
        logger.warning(
            "Нет токена доступа: cookie=%s bearer=%s refresh=%s путь=%s",
            bool(request.cookies.get(ACCESS_COOKIE)),
            bool(get_bearer_token(request)),
            bool(request.cookies.get(REFRESH_COOKIE)),
            request.url.path,
        )
    raise UnauthorizedError(
        "Требуется вход в аккаунт."
        if not raw and not request.cookies.get(REFRESH_COOKIE)
        else "Сессия недействительна. Войдите снова."
    )


async def get_current_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Только администраторы (роль хранится в БД)."""
    if user.role != "admin":
        raise PermissionDeniedError("Требуются права администратора.")
    return user


async def get_optional_user(request: Request, db: DbDep) -> User | None:
    """Пользователь, если токен валиден, иначе None (без ошибок)."""
    raw = get_request_token(request)
    payload = decode_token(raw, "access") if raw else None
    if payload is None:
        return await _user_from_refresh_cookie(request, db)
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError):
        return None
    return await UserRepository(db).get_by_id(user_id)


def require_owner(entity_user_id: int, user: User) -> None:
    """Защита от IDOR: ресурс должен принадлежать пользователю."""
    if entity_user_id != user.id:
        raise NotFoundError("Ресурс не найден.")


CurrentUser = Annotated[User, Depends(get_current_user)]
CurrentAdmin = Annotated[User, Depends(get_current_admin)]
