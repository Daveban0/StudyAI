"""Асинхронная сессия БД: engine, session factory, dependency для роутеров."""
from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    """Лениво создаёт асинхронный engine (повторно используемый).

    В тестах используется NullPool: pytest-asyncio создаёт новый event loop
    на каждый тест, а переиспользование соединений между циклами недопустимо.
    """
    global _engine
    if _engine is None:
        if settings.is_test:
            _engine = create_async_engine(
                settings.database_url,
                echo=False,
                poolclass=NullPool,
            )
        else:
            _engine = create_async_engine(
                settings.database_url,
                echo=False,
                pool_pre_ping=True,
                pool_size=5,
                max_overflow=10,
                pool_recycle=1800,
            )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            get_engine(),
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: сессия на один запрос.

    Транзакция коммитится только при успешном завершении эндпоинта;
    при ошибке — автоматический rollback.
    """
    async with get_session_factory()() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def ping_database() -> bool:
    """Проверка доступности PostgreSQL (healthcheck)."""
    try:
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001 — healthcheck не должен падать
        return False


async def dispose_engine() -> None:
    """Закрывает пул соединений при остановке приложения."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None


def reset_engine_for_tests() -> None:
    """Сброс engine/фабрики (используется в тестах при смене DATABASE_URL).

    Соединения закрываются лениво при следующем обращении к get_engine().
    """
    global _engine, _session_factory
    _engine = None
    _session_factory = None


# Для Alembic env.py и явных мест
def get_async_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return get_session_factory()


__all__ = [
    "get_db",
    "get_engine",
    "get_session_factory",
    "get_async_sessionmaker",
    "ping_database",
    "dispose_engine",
    "reset_engine_for_tests",
    "AsyncSession",
]
