"""Универсальный базовый репозиторий (слой работы с БД).

Репозитории не содержат бизнес-логики — только выборки/изменения.
Все запросы параметризованы через SQLAlchemy (защита от SQL-инъекций).
"""
from __future__ import annotations

from typing import Any, Generic, Sequence, TypeVar

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """CRUD-операции для модели."""

    model: type[ModelT]

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, entity_id: int) -> ModelT | None:
        return await self.session.get(self.model, entity_id)

    async def find_one(self, **filters: Any) -> ModelT | None:
        stmt = select(self.model).filter_by(**filters).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_all(
        self,
        *,
        filters: dict[str, Any] | None = None,
        order_by: Any | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> Sequence[ModelT]:
        stmt = select(self.model)
        if filters:
            stmt = stmt.filter_by(**filters)
        if order_by is not None:
            stmt = stmt.order_by(order_by)
        stmt = stmt.offset(max(offset, 0)).limit(min(max(limit, 1), 500))
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def count(self, **filters: Any) -> int:
        from sqlalchemy import func

        stmt = select(func.count()).select_from(self.model).filter_by(**filters)
        result = await self.session.execute(stmt)
        return int(result.scalar_one())

    async def add(self, entity: ModelT) -> ModelT:
        self.session.add(entity)
        await self.session.flush()
        return entity

    async def update_where(
        self, values: dict[str, Any], **filters: Any
    ) -> int:
        stmt = update(self.model).values(**values).filter_by(**filters)
        result = await self.session.execute(stmt)
        return int(result.rowcount or 0)

    async def delete_by_id(self, entity_id: int) -> bool:
        result = await self.session.execute(
            delete(self.model).where(self.model.id == entity_id)  # type: ignore[attr-defined]
        )
        return bool(result.rowcount)

    async def delete_where(self, **filters: Any) -> int:
        result = await self.session.execute(
            delete(self.model).filter_by(**filters)
        )
        return int(result.rowcount or 0)
