"""Общие FastAPI-зависимости: текущий пользователь, роли, проверки владельца."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, PermissionDeniedError, UnauthorizedError
from app.core.security import ACCESS_COOKIE, decode_token
from app.database.models import User
from app.database.session import get_db
from app.database.repositories import UserRepository

DbDep = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(request: Request, db: DbDep) -> User:
    """Пользователь из HttpOnly-cookie с access JWT.

    Проверяет подпись, срок, тип токена и блокировку аккаунта.
    """
    raw = request.cookies.get(ACCESS_COOKIE)
    if not raw:
        raise UnauthorizedError("Требуется вход в аккаунт.")
    payload = decode_token(raw, "access")
    if payload is None:
        raise UnauthorizedError("Сессия недействительна. Войдите снова.")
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


async def get_current_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Только администраторы (роль хранится в БД)."""
    if user.role != "admin":
        raise PermissionDeniedError("Требуются права администратора.")
    return user


async def get_optional_user(request: Request, db: DbDep) -> User | None:
    """Пользователь, если кука валидна, иначе None (без ошибок)."""
    raw = request.cookies.get(ACCESS_COOKIE)
    if not raw:
        return None
    payload = decode_token(raw, "access")
    if payload is None:
        return None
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
