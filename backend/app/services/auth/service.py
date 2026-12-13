"""Сервис аутентификации: регистрация, вход, ротация refresh, смена пароля."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    UnauthorizedError,
    ValidationAppError,
)
from app.core.redis import incr_with_ttl
from app.core.security import (
    create_token,
    generate_refresh_value,
    hash_password,
    hash_token_value,
    needs_rehash,
    verify_password,
)
from app.database.models import User
from app.database.repositories import (
    RefreshTokenRepository,
    UserRepository,
    UserSettingsRepository,
    UserSubjectRepository,
)

logger = logging.getLogger(__name__)


class AuthService:
    """Бизнес-логика аккаунтов. Токены: JWT (access) + ротируемый refresh."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.tokens = RefreshTokenRepository(session)
        self.settings_repo = UserSettingsRepository(session)
        self.subjects = UserSubjectRepository(session)

    # ---------------- rate limiting (Redis) ----------------
    async def _check_rate(self, bucket: str, key: str) -> None:
        limit = settings.AUTH_RATE_LIMIT_PER_MINUTE
        count = await incr_with_ttl(
            f"auth:{bucket}:{key}", ttl_seconds=60
        )
        if count > limit:
            raise RateLimitError(
                "Слишком много попыток. Подождите минуту и попробуйте снова."
            )

    # ---------------- выдача пары токенов ----------------
    async def _issue_tokens(
        self,
        user: User,
        *,
        user_agent: str | None,
        ip_address: str | None,
    ) -> tuple[str, str]:
        access = create_token(user.id, user.role, "access")
        refresh_raw = generate_refresh_value()
        expires = datetime.now(timezone.utc) + timedelta(
            days=settings.REFRESH_TOKEN_EXPIRE_DAYS
        )
        await self.tokens.create(
            user_id=user.id,
            token_hash=hash_token_value(refresh_raw),
            expires_at=expires,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        return access, refresh_raw

    # ---------------- операции ----------------
    async def register(
        self,
        *,
        email: str,
        name: str,
        password: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, str, str]:
        await self._check_rate("register", ip_address or "unknown")

        existing = await self.users.get_by_email(email)
        if existing is not None:
            raise ConflictError("Пользователь с таким email уже существует.")

        user = await self.users.create(
            email=email,
            name=name,
            password_hash=hash_password(password),
        )
        await self.settings_repo.get_or_create(user.id)
        access, refresh = await self._issue_tokens(
            user, user_agent=user_agent, ip_address=ip_address
        )
        logger.info("Зарегистрирован новый пользователь id=%s", user.id)
        return user, access, refresh

    async def login(
        self,
        *,
        email: str,
        password: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, str, str]:
        ip = ip_address or "unknown"
        email_key = email.strip().lower()
        await self._check_rate("login_ip", ip)
        await self._check_rate("login_email", email_key)

        user = await self.users.get_by_email(email)
        if user is None or not verify_password(user.password_hash, password):
            # Одинаковое сообщение — не раскрываем существование email
            logger.warning("Неудачная попытка входа для email=%s", email_key)
            raise UnauthorizedError("Неверный email или пароль.")

        if user.is_blocked:
            raise PermissionDeniedError("Аккаунт заблокирован администратором.")

        if needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)

        await self.users.touch_login(user.id)
        access, refresh = await self._issue_tokens(
            user, user_agent=user_agent, ip_address=ip_address
        )
        return user, access, refresh

    async def refresh(
        self,
        refresh_raw: str,
        *,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, str, str]:
        """Ротация refresh-токена: старый отзывается, выпускается новый."""
        token_hash = hash_token_value(refresh_raw)
        stored = await self.tokens.get_valid(token_hash)
        if stored is None:
            raise UnauthorizedError("Сессия истекла. Войдите снова.")

        user = await self.users.get_by_id(stored.user_id)
        if user is None:
            raise UnauthorizedError("Сессия истекла. Войдите снова.")
        if user.is_blocked:
            raise PermissionDeniedError("Аккаунт заблокирован администратором.")

        await self.tokens.revoke(token_hash)
        access, refresh_new = await self._issue_tokens(
            user, user_agent=user_agent, ip_address=ip_address
        )
        return user, access, refresh_new

    async def logout(self, refresh_raw: str | None) -> None:
        """Отзыв refresh-токена (выход). Тихо, если токена нет."""
        if refresh_raw:
            await self.tokens.revoke(hash_token_value(refresh_raw))

    async def logout_all(self, user_id: int) -> int:
        return await self.tokens.revoke_all_for_user(user_id)

    async def change_password(
        self,
        user: User,
        *,
        current_password: str,
        new_password: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, str, str]:
        if not verify_password(user.password_hash, current_password):
            raise ValidationAppError("Неверный текущий пароль.")

        user.password_hash = hash_password(new_password)
        await self.session.flush()

        # Все прежние сессии отзываются — выпускаем новую пару для текущей
        await self.tokens.revoke_all_for_user(user.id)
        access, refresh = await self._issue_tokens(
            user, user_agent=user_agent, ip_address=ip_address
        )
        logger.info("Пароль изменён пользователем id=%s", user.id)
        return user, access, refresh

    async def get_profile(self, user_id: int) -> User:
        user = await self.users.get_with_profile(user_id)
        if user is None:
            raise NotFoundError("Пользователь не найден.")
        if user.is_blocked:
            raise PermissionDeniedError("Аккаунт заблокирован администратором.")
        return user
