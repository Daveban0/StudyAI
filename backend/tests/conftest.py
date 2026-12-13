"""Общие фикстуры тестов.

Порядок важен:
1) запускается настоящий PostgreSQL (pgserver) и создаётся БД studyai_test;
2) DATABASE_URL выставляется в окружение ДО импорта приложения;
3) схема накатывается реальными Alembic-миграциями (тестируем их на лету);
4) fakeredis подставляется вместо боевого Redis.
"""
from __future__ import annotations

import atexit
import os
import pathlib
import tempfile
from collections.abc import AsyncIterator, Iterator
from urllib.parse import parse_qs, urlparse

# --- Тестовое окружение (до импорта app.*) ---
os.environ["ENVIRONMENT"] = "test"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["JWT_SECRET"] = "test-jwt-secret-value-0123456789"
# Фейковый ключ — проверяем, что он НИКОГДА не попадёт в ответы/логи
os.environ["AI_API_KEY"] = "sk-test-FAKEKEY-should-never-leak-123456"
os.environ["AI_PROVIDER"] = "openai_compatible"
os.environ["AI_BASE_URL"] = "https://example.invalid/v1"
os.environ["AI_CHAT_MODEL"] = "test-model"
os.environ["AI_VISION_MODEL"] = ""
os.environ.pop("AI_VISION_PROVIDER", None)
os.environ.pop("AI_VISION_API_KEY", None)
os.environ.pop("AI_VISION_BASE_URL", None)
os.environ["REDIS_URL"] = "redis://127.0.0.1:6399/9"  # боевой Redis недоступен в тестах
# Fernet-ключ для шифрования API-ключей в БД (тестовый)
from cryptography.fernet import Fernet  # noqa: E402

os.environ["ENCRYPTION_KEY"] = Fernet.generate_key().decode()

# ================== Настоящий PostgreSQL для тестов ==================
import pgserver  # noqa: E402
import psycopg2  # noqa: E402

_PG_SERVER = None


def _start_postgres() -> None:
    global _PG_SERVER
    data_dir = pathlib.Path(tempfile.mkdtemp(prefix="studyai-pg-"))
    _PG_SERVER = pgserver.get_server(data_dir)
    uri = _PG_SERVER.get_uri()
    host = parse_qs(urlparse(uri).query)["host"][0]

    conn = psycopg2.connect(host=host, dbname="postgres", user="postgres")
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("DROP DATABASE IF EXISTS studyai_test")
        cur.execute("CREATE DATABASE studyai_test")
    conn.close()

    os.environ["DATABASE_URL"] = (
        f"postgresql+asyncpg://postgres@/studyai_test?host={host}"
    )
    atexit.register(_cleanup_postgres)


def _cleanup_postgres() -> None:
    if _PG_SERVER is not None:
        try:
            _PG_SERVER.cleanup()
        except Exception:  # noqa: BLE001
            pass


_start_postgres()

# ================== Alembic: реальная миграция схемы ==================
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

BACKEND_DIR = pathlib.Path(__file__).resolve().parents[1]


def run_migrations() -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(cfg, "head")


run_migrations()

# =====================================================================

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_tables_after_test():
    """Изоляция тестов: очистка всех таблиц после КАЖДОГО теста.

    Синхронная очистка через psycopg2 — не зависит от event loop pytest-asyncio.
    """
    yield
    import app.database.models  # noqa: F401 — регистрация моделей
    from app.database.base import Base

    host = parse_qs(urlparse(os.environ["DATABASE_URL"]).query)["host"][0]
    conn = psycopg2.connect(host=host, dbname="studyai_test", user="postgres")
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
            cur.execute(f"TRUNCATE {names} RESTART IDENTITY CASCADE")
    finally:
        conn.close()


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """TestClient с очисткой кэша настроек после теста."""
    from app.core.config import get_settings
    from app.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


@pytest.fixture()
async def db() -> AsyncIterator:
    """Сессия БД на один тест + откат/очистка всех таблиц после теста."""
    from app.database.base import Base
    from app.database.session import get_session_factory

    import app.database.models  # noqa: F401 — регистрация моделей

    factory = get_session_factory()
    async with factory() as session:
        yield session
        await session.rollback()

    # Изоляция тестов: полная очистка таблиц
    async with factory() as cleanup_session:
        table_names = ", ".join(
            f'"{t.name}"' for t in Base.metadata.sorted_tables
        )
        if table_names:
            await cleanup_session.execute(
                text(f"TRUNCATE {table_names} RESTART IDENTITY CASCADE")
            )
        await cleanup_session.commit()


@pytest.fixture()
def fake_redis(monkeypatch: pytest.MonkeyPatch):
    """Подмена боевого Redis на fakeredis (для rate limit/квот)."""
    import fakeredis.aioredis

    fake = fakeredis.aioredis.FakeRedis(decode_responses=True)
    import app.core.redis as redis_module

    monkeypatch.setattr(redis_module, "_redis", fake)
    yield fake

    async def _close() -> None:
        try:
            await fake.aclose()
        except Exception:  # noqa: BLE001
            pass

    import asyncio

    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            loop.create_task(_close())
    except Exception:  # noqa: BLE001
        pass
