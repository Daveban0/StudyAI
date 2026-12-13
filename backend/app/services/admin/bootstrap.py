"""Bootstrap первого администратора из INITIAL_ADMIN_* (идемоптентно).

Вызывается в lifespan. Создаёт администратора, только если он ещё не создан;
если пользователь с таким email уже есть — повышает его роль.
Пароль никогда не попадает в логи.
"""
from __future__ import annotations

import logging

from app.core.config import settings
from app.core.security import hash_password
from app.database.repositories import UserRepository
from app.database.session import get_session_factory

logger = logging.getLogger(__name__)

MIN_PASSWORD_LENGTH = 8


async def ensure_initial_admin() -> bool:
    email = (settings.INITIAL_ADMIN_EMAIL or "").strip().lower()
    password = settings.INITIAL_ADMIN_PASSWORD or ""
    if not email or not password:
        return False
    if len(password) < MIN_PASSWORD_LENGTH:
        logger.error(
            "INITIAL_ADMIN_PASSWORD короче %s символов — администратор не создан",
            MIN_PASSWORD_LENGTH,
        )
        return False

    async with get_session_factory()() as session:
        repo = UserRepository(session)
        existing = await repo.get_by_email(email)
        if existing is not None:
            if existing.role != "admin":
                await repo.set_role(existing.id, "admin")
                await session.commit()
                logger.info("Пользователь %s повышен до администратора", email)
                return True
            return False
        user = await repo.create(
            email=email,
            name="Администратор",
            password_hash=hash_password(password),
            role="admin",
        )
        await session.commit()
        logger.info("Создан первый администратор %s (id=%s)", email, user.id)
        return True
