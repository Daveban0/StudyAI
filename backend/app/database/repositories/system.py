"""Репозитории системных данных: настройки, AI-провайдер, ошибки."""
from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import (
    AIProviderSetting,
    Announcement,
    ErrorLog,
    SystemSetting,
)
from app.database.repositories.base import BaseRepository


class SystemSettingRepository:
    """Ключ-значение настройки системы (лимиты и т.п.)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, key: str, default: Any = None) -> Any:
        result = await self.session.execute(
            select(SystemSetting).where(SystemSetting.key == key).limit(1)
        )
        row = result.scalar_one_or_none()
        return row.value if row is not None else default

    async def get_all(self) -> list[SystemSetting]:
        result = await self.session.execute(select(SystemSetting).order_by(SystemSetting.key))
        return list(result.scalars().all())

    async def set(
        self, key: str, value: Any, *, description: str | None = None,
        updated_by: int | None = None,
    ) -> SystemSetting:
        result = await self.session.execute(
            select(SystemSetting).where(SystemSetting.key == key).limit(1)
        )
        row = result.scalar_one_or_none()
        if row is None:
            row = SystemSetting(
                key=key, value=value, description=description, updated_by=updated_by
            )
            self.session.add(row)
        else:
            row.value = value
            if description is not None:
                row.description = description
            row.updated_by = updated_by
        await self.session.flush()
        return row

    async def delete(self, key: str) -> bool:
        result = await self.session.execute(
            delete(SystemSetting).where(SystemSetting.key == key)
        )
        return bool(result.rowcount)


class AIProviderSettingRepository(BaseRepository[AIProviderSetting]):
    model = AIProviderSetting

    async def get_by_scope(self, scope: str) -> AIProviderSetting | None:
        """scope: 'chat' | 'vision'."""
        return await self.find_one(scope=scope)

    async def upsert(
        self, scope: str, values: dict[str, Any]
    ) -> AIProviderSetting:
        existing = await self.get_by_scope(scope)
        if existing is None:
            entity = AIProviderSetting(scope=scope, **values)
            return await self.add(entity)
        for field, value in values.items():
            setattr(existing, field, value)
        await self.session.flush()
        return existing

    async def reset_to_env(self, scope: str) -> bool:
        """Сброс настроек провайдера к значениям из .env."""
        result = await self.session.execute(
            update(AIProviderSetting)
            .where(AIProviderSetting.scope == scope)
            .values(
                use_env=True,
                provider=None,
                base_url=None,
                model=None,
                api_key_encrypted=None,
                timeout=None,
                temperature=None,
                max_tokens=None,
                extra_headers=None,
            )
        )
        return bool(result.rowcount)


class ErrorLogRepository(BaseRepository[ErrorLog]):
    model = ErrorLog

    async def record(
        self,
        *,
        error_type: str,
        message: str,
        level: str = "ERROR",
        path: str | None = None,
        method: str | None = None,
        request_id: str | None = None,
        user_id: int | None = None,
        context: dict[str, Any] | None = None,
    ) -> ErrorLog:
        entry = ErrorLog(
            level=level,
            error_type=error_type[:100],
            message=message[:4000],
            path=path,
            method=method,
            request_id=request_id,
            user_id=user_id,
            context=context,
        )
        return await self.add(entry)

    async def recent(self, limit: int = 50) -> list[ErrorLog]:
        result = await self.session.execute(
            select(ErrorLog)
            .order_by(ErrorLog.created_at.desc())
            .limit(min(max(limit, 1), 200))
        )
        return list(result.scalars().all())

    async def purge_older_than_days(self, days: int = 30) -> int:
        from datetime import datetime, timedelta, timezone

        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        result = await self.session.execute(
            delete(ErrorLog).where(ErrorLog.created_at < cutoff)
        )
        return int(result.rowcount or 0)


class AnnouncementRepository(BaseRepository[Announcement]):
    model = Announcement

    async def list_recent(self, limit: int = 50) -> list[Announcement]:
        result = await self.session.execute(
            select(Announcement)
            .order_by(Announcement.created_at.desc(), Announcement.id.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def set_active(self, announcement_id: int, active: bool) -> bool:
        result = await self.session.execute(
            update(Announcement)
            .where(Announcement.id == announcement_id)
            .values(is_active=active)
        )
        return bool(result.rowcount)
