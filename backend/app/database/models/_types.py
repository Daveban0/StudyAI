"""Общие типы колонок для моделей (переносимость PostgreSQL/SQLite в тестах)."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, func
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import mapped_column

# JSONB в PostgreSQL, обычный JSON в прочих СУБД (тесты)
JSONType = JSON().with_variant(postgresql.JSONB(), "postgresql")


def utcnow() -> datetime:
    """Текущий момент в UTC (aware)."""
    return datetime.now(timezone.utc)


def ts_column(**kwargs):
    """Колонка timestamp с timezone и серверным значением now()."""
    return mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        **kwargs,
    )


def ts_onupdate_column(**kwargs):
    """Колонка updated_at: server default now() + onupdate now()."""
    return mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
        **kwargs,
    )
