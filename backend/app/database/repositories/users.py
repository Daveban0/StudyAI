"""Репозиторий пользователей."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.models import RefreshToken, User, UserSettings, UserSubject
from app.database.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    model = User

    async def get_by_email(self, email: str) -> User | None:
        """Поиск по email без учёта регистра (email хранится в нижнем регистре)."""
        stmt = select(User).where(func.lower(User.email) == email.strip().lower())
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_with_profile(self, user_id: int) -> User | None:
        """Пользователь с настройками и предметами (для профиля/ИИ)."""
        stmt = (
            select(User)
            .where(User.id == user_id)
            .options(
                selectinload(User.settings),
                selectinload(User.subjects),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        email: str,
        name: str,
        password_hash: str,
        role: str = "user",
    ) -> User:
        user = User(
            email=email.strip().lower(),
            name=name.strip(),
            password_hash=password_hash,
            role=role,
        )
        self.session.add(user)
        await self.session.flush()
        # Профиль создаётся сразу с дефолтами
        self.session.add(UserSettings(user_id=user.id))
        await self.session.flush()
        return user

    async def touch_login(self, user_id: int) -> None:
        from sqlalchemy import update

        await self.session.execute(
            update(User)
            .where(User.id == user_id)
            .values(last_login_at=datetime.now(timezone.utc))
        )

    async def set_blocked(self, user_id: int, blocked: bool) -> bool:
        from sqlalchemy import update

        result = await self.session.execute(
            update(User).where(User.id == user_id).values(is_blocked=blocked)
        )
        return bool(result.rowcount)

    async def set_role(self, user_id: int, role: str) -> bool:
        from sqlalchemy import update

        result = await self.session.execute(
            update(User).where(User.id == user_id).values(role=role)
        )
        return bool(result.rowcount)

    async def set_onboarded(self, user_id: int) -> None:
        user = await self.get_by_id(user_id)
        if user is not None and not user.is_onboarded:
            user.is_onboarded = True
            await self.session.flush()

    async def count_all(self) -> int:
        return await self.count()

    async def count_active(self, days: int = 30) -> int:
        """Активные пользователи: заходили за последние N дней."""
        from datetime import timedelta

        since = datetime.now(timezone.utc) - timedelta(days=days)
        stmt = select(func.count()).select_from(User).where(
            User.last_login_at >= since
        )
        result = await self.session.execute(stmt)
        return int(result.scalar_one())


class RefreshTokenRepository(BaseRepository[RefreshToken]):
    model = RefreshToken

    async def create(
        self,
        *,
        user_id: int,
        token_hash: str,
        expires_at: datetime,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> RefreshToken:
        token = RefreshToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        return await self.add(token)

    async def get_valid(self, token_hash: str) -> RefreshToken | None:
        """Валидный (не отозванный и не истёкший) refresh-токен."""
        now = datetime.now(timezone.utc)
        stmt = (
            select(RefreshToken)
            .where(
                RefreshToken.token_hash == token_hash,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > now,
            )
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def revoke(self, token_hash: str) -> None:
        from sqlalchemy import update

        await self.session.execute(
            update(RefreshToken)
            .where(RefreshToken.token_hash == token_hash, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(timezone.utc))
        )

    async def revoke_all_for_user(self, user_id: int) -> int:
        from sqlalchemy import update

        result = await self.session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(timezone.utc))
        )
        return int(result.rowcount or 0)


class UserSettingsRepository(BaseRepository[UserSettings]):
    model = UserSettings

    async def get_by_user(self, user_id: int) -> UserSettings | None:
        return await self.find_one(user_id=user_id)

    async def get_or_create(self, user_id: int) -> UserSettings:
        existing = await self.get_by_user(user_id)
        if existing is not None:
            return existing
        settings = UserSettings(user_id=user_id)
        return await self.add(settings)


class UserSubjectRepository(BaseRepository[UserSubject]):
    model = UserSubject

    async def list_for_user(self, user_id: int) -> list[UserSubject]:
        stmt = (
            select(UserSubject)
            .where(UserSubject.user_id == user_id)
            .order_by(UserSubject.is_primary.desc(), UserSubject.id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def replace_for_user(
        self, user_id: int, subjects: list[str], primary: str | None = None
    ) -> list[UserSubject]:
        """Полная замена списка предметов пользователя (дедупликация имён)."""
        await self.delete_where(user_id=user_id)
        seen: set[str] = set()
        created: list[UserSubject] = []
        for raw in subjects:
            name = raw.strip().lower()
            if not name or name in seen:
                continue
            seen.add(name)
            entity = UserSubject(
                user_id=user_id,
                name=name,
                is_primary=(primary is not None and name == primary.strip().lower()),
            )
            created.append(await self.add(entity))
        return created
