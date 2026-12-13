"""Declarative Base SQLAlchemy 2.0 для всех моделей."""
from __future__ import annotations

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Единые имена ограничений (важно для воспроизводимых Alembic-миграций)
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Базовый класс ORM-моделей."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)

    # server_default/onupdate-значения (created_at, updated_at) подтягиваются
    # сразу при flush (RETURNING) — без отложенной загрузки, которая
    # недопустима в асинхронном контексте (MissingGreenlet).
    __mapper_args__ = {"eager_defaults": True}
